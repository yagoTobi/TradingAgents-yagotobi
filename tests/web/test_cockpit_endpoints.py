"""Cockpit endpoints: /analysis/{job_id}/progress, /stream DB fallback, /jobs/{id}.

These endpoints resolve a job from the per-process JobManager when present and
fall back to the persisted ``analyses`` row (T13) when not — the fix for a
restarted backend / cross-replica miss that used to 404. Tests seed a real
SQLite store on a temp DB and toggle ``job_manager._jobs`` to simulate a
restart (empty in-memory registry).
"""

from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from tradingagents.storage.store import get_store, reset_store_cache
from web.backend.job_manager import Job, job_manager
from web.backend.main import app
from web.backend.models import AnalysisRequest


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_STORAGE", "local")
    monkeypatch.setenv("TRADINGAGENTS_DB_PATH", str(tmp_path / "analyses.db"))
    reset_store_cache()
    saved = dict(job_manager._jobs)
    job_manager._jobs.clear()
    try:
        yield TestClient(app)
    finally:
        job_manager._jobs.clear()
        job_manager._jobs.update(saved)
        reset_store_cache()


def _make_request(ticker: str = "AAPL", analysts=("market",)) -> AnalysisRequest:
    return AnalysisRequest(
        ticker=ticker,
        analysis_date="2026-01-15",
        analysts=list(analysts),
        llm_provider="openai",
        deep_think_llm="gpt-5.5",
        quick_think_llm="gpt-5.4-mini",
    )


def _seed_started(store, *, run_id, job_id, ticker="AAPL", started_at=1700000000.0):
    store.record_run_started(
        run_id=run_id,
        ticker=ticker,
        trade_date="2026-01-15",
        started_at=started_at,
        job_id=job_id,
    )


def _seed_completed(store, *, run_id, completed_at, rating_raw):
    store.record_run_completed(
        run_id=run_id,
        completed_at=completed_at,
        rating_raw=rating_raw,
        decision_bucket=(rating_raw or "").upper() or None,
        price_target=None,
        horizon_days_min=None,
        horizon_days_max=None,
        horizon_raw=None,
        llm_calls=0,
        tool_calls=0,
        tokens_in=0,
        tokens_out=0,
        cost_usd=0.0,
        state_log_path=None,
        reports_dir=None,
        pretty_report_dir=None,
        state_summary=None,
    )


def _parse_sse(text: str) -> list[dict]:
    events: list[dict] = []
    for line in text.splitlines():
        if line.startswith("data: "):
            events.append(json.loads(line[len("data: "):]))
    return events


# ---------- /analysis/{job_id}/progress ----------


@pytest.mark.unit
def test_progress_live_job_returns_snapshot_and_memory_status(client):
    store = get_store()
    run_id = "AAPL_2026-01-15_1700000000"
    _seed_started(store, run_id=run_id, job_id="job-live")
    snapshot = {
        "status": "running",
        "jobId": "job-live",
        "ticker": "AAPL",
        "analysisDate": "2026-01-15",
        "decision": None,
        "agentTeams": [],
        "messages": [
            {
                "id": "1",
                "timestamp": "12:00:00",
                "msg_type": "System",
                "content": "working",
            }
        ],
        "reportSections": {},
        "activeReportSection": None,
        "researchDebate": None,
        "riskDebate": None,
        "stats": {
            "llm_calls": 0,
            "tool_calls": 0,
            "tokens_in": 0,
            "tokens_out": 0,
            "cost_usd": 0,
            "elapsed_seconds": 0,
            "agents_completed": 0,
            "agents_total": 0,
        },
        "errorMessage": None,
        "streamDone": False,
    }
    store.record_run_progress(
        run_id=run_id, progress_json=json.dumps(snapshot), progress_updated_at=1700000123.0
    )

    job_manager._jobs["job-live"] = Job(
        job_id="job-live",
        status="running",
        request=_make_request(),
        created_at=1700000000.0,
        run_id=run_id,
    )

    resp = client.get("/api/analysis/job-live/progress")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "running"
    assert body["snapshot"] == snapshot
    assert body["progress_updated_at"] == 1700000123


@pytest.mark.unit
def test_progress_live_queued_job_without_run_id_has_null_snapshot(client):
    job_manager._jobs["job-queued"] = Job(
        job_id="job-queued",
        status="queued",
        request=_make_request(),
        created_at=time.time(),
    )

    resp = client.get("/api/analysis/job-queued/progress")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "queued"
    assert body["snapshot"] is None


@pytest.mark.unit
def test_progress_absent_job_falls_back_to_db(client):
    store = get_store()
    run_id = "MSFT_2026-01-15_1700000001"
    _seed_started(store, run_id=run_id, job_id="job-dead", ticker="MSFT", started_at=1700000001.0)
    snapshot = {
        "status": "completed",
        "jobId": "job-dead",
        "decision": "BUY",
        "ticker": "MSFT",
        "analysisDate": "2026-01-15",
        "agentTeams": [],
        "messages": [],
        "reportSections": {},
        "activeReportSection": None,
        "researchDebate": None,
        "riskDebate": None,
        "stats": {
            "llm_calls": 0,
            "tool_calls": 0,
            "tokens_in": 0,
            "tokens_out": 0,
            "cost_usd": 0,
            "elapsed_seconds": 0,
            "agents_completed": 0,
            "agents_total": 0,
        },
        "errorMessage": None,
        "streamDone": True,
    }
    store.record_run_progress(
        run_id=run_id, progress_json=json.dumps(snapshot), progress_updated_at=1700000200.0
    )
    _seed_completed(store, run_id=run_id, completed_at=1700000200.0, rating_raw="BUY")

    resp = client.get("/api/analysis/job-dead/progress")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "completed"
    assert body["snapshot"] == snapshot


@pytest.mark.unit
def test_progress_reconciled_run_reports_interrupted(client):
    store = get_store()
    run_id = "TSLA_2026-01-15_1700000002"
    _seed_started(store, run_id=run_id, job_id="job-orphan", ticker="TSLA", started_at=1700000002.0)

    assert store.reconcile_orphaned_runs(live_job_ids=set()) == 1

    resp = client.get("/api/analysis/job-orphan/progress")

    assert resp.status_code == 200
    assert resp.json()["status"] == "interrupted"


@pytest.mark.unit
def test_progress_unknown_id_returns_404(client):
    resp = client.get("/api/analysis/genuinely-unknown/progress")
    assert resp.status_code == 404


# ---------- /analysis/{job_id}/stream ----------


@pytest.mark.unit
def test_stream_completed_not_in_memory_replays_terminal_then_stream_end(client):
    store = get_store()
    run_id = "NVDA_2026-01-15_1700000003"
    _seed_started(store, run_id=run_id, job_id="job-completed", ticker="NVDA", started_at=1700000003.0)
    _seed_completed(store, run_id=run_id, completed_at=1700000300.0, rating_raw="BUY")

    resp = client.get("/api/analysis/job-completed/stream")

    assert resp.status_code == 200
    events = _parse_sse(resp.text)
    assert events[0]["type"] == "analysis_complete"
    assert events[0]["payload"]["decision"] == "BUY"
    assert events[-1]["type"] == "stream_end"


@pytest.mark.unit
def test_stream_interrupted_not_in_memory_replays_error_then_stream_end(client):
    store = get_store()
    run_id = "AMD_2026-01-15_1700000004"
    _seed_started(store, run_id=run_id, job_id="job-interrupted", ticker="AMD", started_at=1700000004.0)
    store.reconcile_orphaned_runs(live_job_ids=set())

    resp = client.get("/api/analysis/job-interrupted/stream")

    assert resp.status_code == 200
    events = _parse_sse(resp.text)
    assert events[0]["type"] == "error"
    assert events[-1]["type"] == "stream_end"


@pytest.mark.unit
def test_stream_unknown_id_returns_404(client):
    resp = client.get("/api/analysis/genuinely-unknown/stream")
    assert resp.status_code == 404


@pytest.mark.unit
def test_stream_live_job_drains_in_memory_queue(client):
    job = Job(
        job_id="job-live-stream",
        status="running",
        request=_make_request(),
        created_at=time.time(),
    )
    job._event_queue.put_nowait(json.dumps({"type": "message", "payload": {"content": "hello"}}))
    job._event_queue.put_nowait(json.dumps({"type": "stream_end", "payload": {}}))
    job_manager._jobs["job-live-stream"] = job

    resp = client.get("/api/analysis/job-live-stream/stream")

    assert resp.status_code == 200
    events = _parse_sse(resp.text)
    assert events[0]["type"] == "message"
    assert events[-1]["type"] == "stream_end"


# ---------- /jobs/{job_id} ----------


@pytest.mark.unit
def test_get_job_resolves_from_db_after_simulated_restart(client):
    store = get_store()
    run_id = "GOOG_2026-01-15_1700000005"
    _seed_started(store, run_id=run_id, job_id="job-restart", ticker="GOOG", started_at=1700000005.0)
    _seed_completed(store, run_id=run_id, completed_at=1700000400.0, rating_raw="SELL")

    resp = client.get("/api/jobs/job-restart")

    assert resp.status_code == 200
    body = resp.json()
    assert body["job_id"] == "job-restart"
    assert body["status"] == "completed"
    assert body["ticker"] == "GOOG"
    assert body["analysis_date"] == "2026-01-15"
    assert body["decision"] == "SELL"


@pytest.mark.unit
def test_get_job_prefers_in_memory_over_db(client):
    store = get_store()
    run_id = "AAPL_2026-01-15_1700000006"
    _seed_started(store, run_id=run_id, job_id="job-both", started_at=1700000006.0)
    _seed_completed(store, run_id=run_id, completed_at=1700000500.0, rating_raw="SELL")
    job_manager._jobs["job-both"] = Job(
        job_id="job-both",
        status="running",
        request=_make_request(),
        created_at=1700000006.0,
        run_id=run_id,
    )

    resp = client.get("/api/jobs/job-both")

    assert resp.status_code == 200
    assert resp.json()["status"] == "running"


@pytest.mark.unit
def test_get_job_unknown_id_returns_404(client):
    resp = client.get("/api/jobs/genuinely-unknown")
    assert resp.status_code == 404
