"""Tests for in-flight progress snapshotting and startup reconciliation.

Covers, per the task brief:
(a) driving the worker with a mocked graph chunk sequence and asserting the
    persisted progress_json mirrors agent statuses / report sections / stats
    after each transition;
(b) snapshot writes are throttled to the configured interval (high-value
    transitions still flush immediately);
(c) a running/queued row with no live in-memory job is reconciled to
    'interrupted' at startup;
(d) a DB failure during snapshotting is swallowed and never aborts the run.
Plus the 50-entry message-feed cap and the column round-trip.
"""

from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from web.backend.progress_snapshot import ProgressSnapshotter

# ---------- helpers / fakes ----------


def _agent_statuses(snap: dict) -> dict:
    return {
        a["agent"]: a["status"]
        for team in snap["agentTeams"]
        for a in team["agents"]
    }


class _RecordingStore:
    """Captures every progress write; optionally fails them to prove best-effort."""

    def __init__(self, *, fail_progress: bool = False) -> None:
        self.progress_writes: list[tuple[str, dict, int]] = []
        self.started: list[dict] = []
        self.completed: list[dict] = []
        self.failed: list[dict] = []
        self._fail_progress = fail_progress

    def record_run_started(self, **kwargs) -> None:
        self.started.append(kwargs)

    def record_run_completed(self, **kwargs) -> None:
        self.completed.append(kwargs)

    def record_run_failed(self, **kwargs) -> None:
        self.failed.append(kwargs)

    def record_run_progress(self, *, run_id, progress_json, progress_updated_at) -> None:
        if self._fail_progress:
            raise RuntimeError("simulated SQLite write failure")
        import json

        self.progress_writes.append(
            (run_id, json.loads(progress_json), progress_updated_at)
        )


class _FakeLoop:
    def call_soon_threadsafe(self, fn, arg) -> None:
        fn(arg)


class _StreamGraph:
    def __init__(self, chunks) -> None:
        self._chunks = chunks

    def stream(self, init_state, **kwargs):
        yield from self._chunks


def _make_fake_graph_cls(chunks, results_dir):
    class FakeGraph:
        def __init__(self, selected_analysts=None, config=None, callbacks=None) -> None:
            self.config = {"results_dir": results_dir}
            self.graph = _StreamGraph(chunks)
            self.propagator = SimpleNamespace(
                create_initial_state=lambda ticker, date: {},
                get_graph_args=lambda callbacks=None: {},
            )

        def process_signal(self, text):
            return "BUY"

        def _log_state(self, *args, **kwargs) -> None:
            pass

    return FakeGraph


_CHUNKS = [
    {"market_report": "Market analysis body"},
    {
        "investment_debate_state": {
            "bull_history": "Bull argues up",
            "bear_history": "",
            "judge_decision": "",
            "count": 1,
        }
    },
    {
        "investment_debate_state": {
            "bull_history": "Bull argues up",
            "bear_history": "Bear argues down",
            "judge_decision": "Manager decides BUY",
            "count": 2,
        }
    },
    {"trader_investment_plan": "Trader will buy"},
    {
        "risk_debate_state": {
            "aggressive_history": "Agg yes",
            "conservative_history": "Con caution",
            "neutral_history": "Neu balanced",
            "judge_decision": "PM final: BUY",
            "count": 3,
            "latest_speaker": "neutral",
        }
    },
    {"final_trade_decision": "FINAL: BUY. Rating BUY. Price target $250. Horizon 30-90 days."},
]


def _run_worker(*, chunks, store, monkeypatch, tmp_path, job_id="test-job", analysts=("market",)):
    from web.backend import analysis_worker
    from web.backend.job_manager import Job, job_manager
    from web.backend.models import AnalysisRequest

    monkeypatch.setattr(analysis_worker, "get_store", lambda: store)
    monkeypatch.setattr(
        analysis_worker, "TradingAgentsGraph", _make_fake_graph_cls(chunks, str(tmp_path))
    )

    request = AnalysisRequest(
        ticker="AAPL",
        analysis_date="2026-01-15",
        analysts=list(analysts),
        llm_provider="openai",
        deep_think_llm="gpt-5.5",
        quick_think_llm="gpt-5.4-mini",
        max_debate_rounds=1,
        max_risk_discuss_rounds=1,
    )
    job = Job(
        job_id=job_id,
        status="queued",
        request=request,
        created_at=time.time(),
        _loop=_FakeLoop(),
    )
    job_manager._jobs[job_id] = job
    try:
        analysis_worker.run_analysis_worker(job)
    finally:
        job_manager._jobs.pop(job_id, None)
    return job


# ---------- (a) worker-driven snapshot content ----------


@pytest.mark.unit
def test_worker_persists_progress_snapshots_across_transitions(tmp_path, monkeypatch):
    store = _RecordingStore()
    job = _run_worker(chunks=_CHUNKS, store=store, monkeypatch=monkeypatch, tmp_path=tmp_path)

    assert job.status == "completed"
    assert store.progress_writes, "expected at least one progress snapshot to be written"

    # An intermediate snapshot proves per-transition capture: the first analyst
    # is done while the Trader has not yet started.
    assert any(
        _agent_statuses(snap).get("Market Analyst") == "completed"
        and _agent_statuses(snap).get("Trader") == "pending"
        for _, snap, _ in store.progress_writes
    )

    final = store.progress_writes[-1][1]
    statuses = _agent_statuses(final)
    assert set(statuses.values()) == {"completed"}
    assert final["status"] == "completed"
    assert final["decision"] == "BUY"
    assert final["streamDone"] is True

    sections = final["reportSections"]
    assert set(sections) >= {
        "market_report",
        "investment_plan",
        "trader_investment_plan",
        "final_trade_decision",
    }
    assert sections["market_report"]["content"] == "Market analysis body"
    assert sections["market_report"]["title"] == "Market Analysis"

    assert final["researchDebate"]["is_final"] is True
    assert final["researchDebate"]["manager"] == "Manager decides BUY"
    assert final["riskDebate"]["is_final"] is True

    stats = final["stats"]
    assert stats["agents_total"] == 9
    assert stats["agents_completed"] == 9
    assert set(stats) >= {
        "llm_calls",
        "tool_calls",
        "tokens_in",
        "tokens_out",
        "cost_usd",
        "elapsed_seconds",
        "agents_completed",
        "agents_total",
    }


# ---------- (b) throttle ----------


@pytest.mark.unit
def test_snapshot_writes_are_throttled_to_interval():
    clock = {"t": 100.0}
    snap = ProgressSnapshotter(
        ["market"], "AAPL", "2026-01-15", "job-1",
        interval=3.0, time_fn=lambda: clock["t"],
    )
    store = _RecordingStore()

    def feed(event, t):
        clock["t"] = t
        hv = snap.observe(event)
        snap.maybe_write(store, "run-1", force=hv)
        return hv

    msg = {"type": "message", "payload": {"timestamp": "x", "msg_type": "System", "content": "m"}}

    # First write always fires (no prior write); the next two land inside the
    # 3s window and are throttled away.
    assert feed(msg, 100.0) is False
    feed(msg, 100.5)
    feed(msg, 102.9)
    assert len(store.progress_writes) == 1

    # Crossing the interval boundary allows the next throttled write.
    feed(msg, 103.0)
    assert len(store.progress_writes) == 2

    # A real agent-status transition is high-value and flushes immediately,
    # even though it is well within the interval.
    assert feed(
        {"type": "agent_status", "payload": {"agent": "Market Analyst", "status": "in_progress"}},
        103.1,
    ) is True
    assert len(store.progress_writes) == 3

    # Re-emitting the SAME status is not a transition -> throttled again.
    assert feed(
        {"type": "agent_status", "payload": {"agent": "Market Analyst", "status": "in_progress"}},
        103.2,
    ) is False
    feed(msg, 103.3)
    assert len(store.progress_writes) == 3


# ---------- message-feed cap ----------


@pytest.mark.unit
def test_message_feed_capped_at_50_newest_first():
    snap = ProgressSnapshotter(["market"], "AAPL", "2026-01-15", "job-1")
    for i in range(60):
        snap.observe(
            {"type": "message", "payload": {"timestamp": f"t{i}", "msg_type": "System", "content": f"msg{i}"}}
        )
    messages = snap.snapshot_dict()["messages"]
    assert len(messages) == 50
    assert messages[0]["content"] == "msg59"
    assert messages[-1]["content"] == "msg10"


@pytest.mark.unit
def test_tool_calls_share_the_message_feed():
    snap = ProgressSnapshotter(["market"], "AAPL", "2026-01-15", "job-1")
    snap.observe({"type": "message", "payload": {"timestamp": "t0", "msg_type": "Agent", "content": "hello"}})
    snap.observe(
        {"type": "tool_call", "payload": {"timestamp": "t1", "tool_name": "get_news", "args": "AAPL"}}
    )
    messages = snap.snapshot_dict()["messages"]
    assert messages[0]["msg_type"] == "Tool"
    assert messages[0]["content"] == "get_news(AAPL)"
    assert messages[1]["msg_type"] == "Agent"


# ---------- (c) startup reconciliation ----------


@pytest.mark.unit
def test_reconcile_marks_orphaned_running_and_queued_rows(tmp_path):
    from tradingagents.storage import analysis_store

    db = tmp_path / "analyses.db"
    with analysis_store.open_db(db) as conn:
        analysis_store.record_run_started(
            conn, run_id="R_LIVE", ticker="AAPL", trade_date="2026-01-15",
            started_at=1700000000.0, job_id="job-live",
        )
        analysis_store.record_run_started(
            conn, run_id="R_DEAD", ticker="MSFT", trade_date="2026-01-15",
            started_at=1700000001.0, job_id="job-dead",
        )
        analysis_store.record_run_started(
            conn, run_id="R_NULLJOB", ticker="TSLA", trade_date="2026-01-15",
            started_at=1700000002.0, job_id=None,
        )
        conn.execute("UPDATE analyses SET status='queued' WHERE run_id='R_NULLJOB'")
        analysis_store.record_run_started(
            conn, run_id="R_DONE", ticker="NVDA", trade_date="2026-01-15",
            started_at=1700000003.0, job_id="job-done",
        )
        conn.execute("UPDATE analyses SET status='completed' WHERE run_id='R_DONE'")

        n = analysis_store.reconcile_orphaned_runs(conn, live_job_ids={"job-live"})

        assert n == 2
        assert analysis_store.get_run(conn, "R_LIVE")["status"] == "running"
        assert analysis_store.get_run(conn, "R_DEAD")["status"] == "interrupted"
        assert analysis_store.get_run(conn, "R_NULLJOB")["status"] == "interrupted"
        assert analysis_store.get_run(conn, "R_DONE")["status"] == "completed"


@pytest.mark.unit
def test_sqlite_store_reconcile_wrapper_interrupts_when_no_live_jobs(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_DB_PATH", str(tmp_path / "store.db"))
    from tradingagents.storage.sqlite_store import SqliteAnalysisStore

    store = SqliteAnalysisStore()
    store.record_run_started(
        run_id="R1", ticker="AAPL", trade_date="2026-01-15",
        started_at=1700000000.0, job_id="jx",
    )

    n = store.reconcile_orphaned_runs(live_job_ids=set())

    assert n == 1
    assert store.get_run("R1")["status"] == "interrupted"


@pytest.mark.unit
def test_update_run_progress_round_trips_through_column(tmp_path):
    from tradingagents.storage import analysis_store

    db = tmp_path / "analyses.db"
    with analysis_store.open_db(db) as conn:
        analysis_store.record_run_started(
            conn, run_id="R1", ticker="AAPL", trade_date="2026-01-15",
            started_at=1700000000.0, job_id="jx",
        )
        analysis_store.update_run_progress(
            conn, run_id="R1", progress_json='{"status":"running"}', progress_updated_at=1700000123.7,
        )
        row = analysis_store.get_run(conn, "R1")

    assert row["progress_json"] == '{"status":"running"}'
    assert row["progress_updated_at"] == 1700000123


# ---------- (d) best-effort persistence ----------


@pytest.mark.unit
def test_db_failure_during_snapshot_does_not_abort_run(tmp_path, monkeypatch):
    store = _RecordingStore(fail_progress=True)
    job = _run_worker(
        chunks=_CHUNKS, store=store, monkeypatch=monkeypatch, tmp_path=tmp_path, job_id="job-d",
    )

    # Every snapshot write raised, yet the analysis ran to completion.
    assert store.progress_writes == []
    assert job.status == "completed"
    assert job.decision == "BUY"
    assert len(store.completed) == 1
    assert store.failed == []
