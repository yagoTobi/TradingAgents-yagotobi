"""Tests for the guarded OpenAI-fallback re-summarise backfill.

Exercises :mod:`tradingagents.storage.news_backfill` against a seeded fixture
``news.db`` with a mocked LLM factory (mirrors the ``_StubLLM`` / ``_StubClient``
conventions in ``tests/test_summarize.py``): dry-run targeting + no-write proof,
``--apply`` flipping error rows to a valid Bedrock summary, idempotency (a second
apply targets zero rows), and per-row failure isolation with reasons. No live
LLM calls -- the factory is always stubbed.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import pytest

from tradingagents.storage import news_backfill, news_store


@dataclass(frozen=True, slots=True)
class _Message:
    content: str
    usage_metadata: dict[str, int] | None = None


class _StubLLM:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls: list[list[dict[str, str]]] = []

    def invoke(self, messages):
        self.calls.append(messages)
        return self._responses.pop(0)


class _StubClient:
    def __init__(self, llm):
        self._llm = llm

    def get_llm(self):
        return self._llm


class _RoutingLLM:
    """Invalid JSON for transcripts tagged ``BADJSON``, valid otherwise.

    Keys off the transcript marker (which survives into the repair turn) rather
    than call order, so a bad row fails both attempts regardless of the order in
    which the backfill visits rows.
    """

    def __init__(self):
        self.calls: list[list[dict[str, str]]] = []

    def invoke(self, messages):
        self.calls.append(messages)
        joined = " ".join(m["content"] for m in messages)
        if "BADJSON" in joined:
            return _Message(content="not valid json")
        return _Message(
            content=_summary_json(
                ["claim one", "claim two", "claim three", "claim four"],
                [{"ticker": "AAPL", "stance": "bullish"}],
                "bullish",
            ),
            usage_metadata={"input_tokens": 100, "output_tokens": 50},
        )


class _ExplodingClient:
    def get_llm(self):
        raise AssertionError("llm_factory must not run on a zero-target run")


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "news.db"


def _summary_json(bullets, tickers, overall_stance="neutral", headline="Overall takeaway") -> str:
    return json.dumps(
        {"headline": headline, "bullets": bullets, "tickers": tickers, "overall_stance": overall_stance}
    )


def _seed_video(
    conn,
    video_id: str,
    *,
    transcript: str = "Apple bullish. Tesla flat.",
    channel_id: str = "UCbackfill",
    channel_name: str = "Analyst",
    published_at: str = "2026-07-18T12:00:00+00:00",
    transcript_status: str = "ok",
) -> None:
    news_store.upsert_video(
        conn,
        video_id=video_id,
        channel_id=channel_id,
        channel_name=channel_name,
        lang="en",
        title=f"Video {video_id}",
        published_at=published_at,
        url=f"https://www.youtube.com/watch?v={video_id}",
        transcript=transcript,
        transcript_status=transcript_status,
    )


def _seed_error_openai(conn, video_id: str, **video_kwargs) -> None:
    """A row with the exact bug signature: stance=error, provider=openai."""
    _seed_video(conn, video_id, **video_kwargs)
    news_store.upsert_video_report(
        conn,
        video_id=video_id,
        summary="Summary failed: API key for provider 'openai' is not set",
        bullets={
            "status": "error",
            "partial": False,
            "bullets": [],
            "error": "API key for provider 'openai' is not set",
            "error_type": "summary_error",
        },
        overall_stance="error",
        summary_model="gpt-5.4-mini",
        summary_provider="openai",
    )


def _seed_report(conn, video_id: str, *, stance: str, provider: str, **video_kwargs) -> None:
    _seed_video(conn, video_id, **video_kwargs)
    news_store.upsert_video_report(
        conn,
        video_id=video_id,
        summary="untouched",
        bullets={"status": "ok", "partial": False, "bullets": ["a", "b", "c"]},
        overall_stance=stance,
        summary_model="m",
        summary_provider=provider,
    )


def _reports_hash(conn) -> str:
    rows = conn.execute("SELECT * FROM video_reports ORDER BY video_id").fetchall()
    blob = json.dumps([dict(r) for r in rows], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def _bedrock_factory(responses):
    llm = _StubLLM(responses)

    def factory(provider: str, model: str):
        assert provider == "bedrock", f"backfill must force bedrock, got {provider!r}"
        return _StubClient(llm)

    return factory, llm


@pytest.mark.unit
def test_backfill_dry_run_lists_only_error_openai_rows_and_writes_nothing(db_path: Path):
    def exploding_factory(provider: str, model: str):
        return _ExplodingClient()

    with news_store.open_db(db_path) as conn:
        _seed_error_openai(conn, "err_openai_1")
        _seed_error_openai(conn, "err_openai_2")
        # Control rows that must NOT be targeted:
        _seed_report(conn, "ok_bedrock", stance="bullish", provider="bedrock")  # 47-successful analog
        _seed_report(conn, "ok_openai", stance="bullish", provider="openai")    # openai but not error
        _seed_report(conn, "err_bedrock", stance="error", provider="bedrock")   # error but not openai
        _seed_video(conn, "blocked_norep", transcript="", transcript_status="blocked")  # no report

        before = _reports_hash(conn)
        result = news_backfill.run_backfill(conn, apply=False, llm_factory=exploding_factory)
        after = _reports_hash(conn)

    assert result.applied is False
    assert sorted(r["video_id"] for r in result.targeted) == ["err_openai_1", "err_openai_2"]
    assert result.fixed == 0
    assert result.still_failing == 0
    assert result.estimated_cost_usd > 0.0
    # Each projected row carries the operator-facing fields.
    assert all({"video_id", "title", "channel"} <= set(row) for row in result.targeted)
    # Dry-run writes nothing: the video_reports rows are byte-for-byte unchanged.
    assert before == after


@pytest.mark.unit
def test_backfill_apply_flips_targeted_rows_to_bedrock_with_valid_stance_and_bullets(db_path: Path):
    factory, _llm = _bedrock_factory([
        _Message(
            content=_summary_json(
                ["b1", "b2", "b3", "b4"], [{"ticker": "AAPL", "stance": "bullish"}], "bullish"
            ),
            usage_metadata={"input_tokens": 100, "output_tokens": 40},
        ),
        _Message(
            content=_summary_json(["c1", "c2", "c3"], [], "bearish"),
            usage_metadata={"input_tokens": 90, "output_tokens": 30},
        ),
    ])

    with news_store.open_db(db_path) as conn:
        _seed_error_openai(conn, "err_a", published_at="2026-07-18T12:00:00+00:00")
        _seed_error_openai(conn, "err_b", published_at="2026-07-17T12:00:00+00:00")
        _seed_report(conn, "ok_bedrock", stance="bullish", provider="bedrock")

        result = news_backfill.run_backfill(conn, apply=True, llm_factory=factory)

        rep_a = news_store.get_video_report(conn, "err_a")
        rep_b = news_store.get_video_report(conn, "err_b")
        untouched = news_store.get_video_report(conn, "ok_bedrock")

    assert result.applied is True
    assert result.fixed == 2
    assert result.still_failing == 0
    assert result.failures == []
    for rep in (rep_a, rep_b):
        assert rep["overall_stance"] in ("bullish", "bearish", "neutral")
        assert rep["summary_provider"] == "bedrock"
        payload = json.loads(rep["bullets_json"])
        assert payload["status"] == "ok"
        assert 3 <= len(payload["bullets"]) <= 6
    # The pre-existing bedrock success is left completely alone.
    assert untouched["summary_provider"] == "bedrock"
    assert untouched["summary"] == "untouched"


@pytest.mark.unit
def test_backfill_apply_is_idempotent_second_run_targets_zero_rows(db_path: Path):
    factory, _llm = _bedrock_factory([
        _Message(content=_summary_json(["b1", "b2", "b3"], [], "neutral")),
        _Message(content=_summary_json(["c1", "c2", "c3"], [], "neutral")),
    ])

    def exploding_factory(provider: str, model: str):
        return _ExplodingClient()

    with news_store.open_db(db_path) as conn:
        _seed_error_openai(conn, "err_1")
        _seed_error_openai(conn, "err_2")

        first = news_backfill.run_backfill(conn, apply=True, llm_factory=factory)
        # Second run: every row is now provider='bedrock', so the SQL filter
        # yields zero targets and the (exploding) factory is never touched.
        second = news_backfill.run_backfill(conn, apply=True, llm_factory=exploding_factory)

    assert first.fixed == 2
    assert first.still_failing == 0
    assert second.targeted == []
    assert second.fixed == 0
    assert second.still_failing == 0


@pytest.mark.unit
def test_backfill_apply_isolates_per_row_failure_and_reports_reason(db_path: Path):
    routing = _RoutingLLM()

    def factory(provider: str, model: str):
        assert provider == "bedrock"
        return _StubClient(routing)

    with news_store.open_db(db_path) as conn:
        _seed_error_openai(
            conn, "err_ok", transcript="OKGOOD body", published_at="2026-07-18T12:00:00+00:00"
        )
        _seed_error_openai(
            conn, "err_bad", transcript="BADJSON body", published_at="2026-07-17T12:00:00+00:00"
        )

        result = news_backfill.run_backfill(conn, apply=True, llm_factory=factory)

        rep_ok = news_store.get_video_report(conn, "err_ok")
        rep_bad = news_store.get_video_report(conn, "err_bad")

    # One row fixed, one still failing -- the bad row did not abort the batch.
    assert result.fixed == 1
    assert result.still_failing == 1
    assert [vid for vid, _reason in result.failures] == ["err_bad"]
    reason = dict(result.failures)["err_bad"]
    assert "summary_error" in reason
    # Good row recovered via the bedrock path ...
    assert rep_ok["summary_provider"] == "bedrock"
    assert json.loads(rep_ok["bullets_json"])["status"] == "ok"
    # ... bad row remains an error with a recorded reason.
    assert rep_bad["overall_stance"] == "error"
    assert json.loads(rep_bad["bullets_json"])["status"] == "error"
