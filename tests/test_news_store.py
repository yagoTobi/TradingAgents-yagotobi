"""Tests for the news.db SQLite store (YouTube digest ingestion + Dataroma).

Covers schema bootstrap (all 6 tables + key columns + schema-version pragma),
per-ticker opposite stances for one video, Dataroma dedup no-op on the
``(kind, investor_code, as_of)`` key, and the ``DigestRefreshJob`` lifecycle:
dedup rejection of a second concurrent refresh, atomic single-winner claim,
poll, partial update, and no-op cancel semantics.

Mirrors the style of ``tests/test_ledger_store.py``: ``@pytest.mark.unit``,
``tmp_path`` fixtures, explicit db path passed to ``open_db``.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from tradingagents.storage import news_store


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "news.db"


EXPECTED_TABLES = {
    "videos",
    "video_reports",
    "report_tickers",
    "analyst_views",
    "dataroma_snapshots",
    "dataroma_managers",
    "dataroma_activity",
    "sec13f_holdings",
    "digest_refresh_jobs",
}


# ---------- schema bootstrap ----------


@pytest.mark.unit
def test_open_db_creates_all_tables_and_sets_schema_version(db_path: Path):
    with news_store.open_db(db_path) as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        assert version == news_store.SCHEMA_VERSION

        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert tables >= EXPECTED_TABLES


@pytest.mark.unit
def test_videos_table_has_expected_columns(db_path: Path):
    with news_store.open_db(db_path) as conn:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(videos)").fetchall()}
    expected = {
        "video_id", "channel_id", "channel_name", "lang", "title",
        "published_at", "url", "transcript", "transcript_type",
        "transcript_status", "attempt_count", "next_retry_at",
        "last_error", "fetched_at",
    }
    assert expected <= cols


@pytest.mark.unit
def test_all_six_tables_expose_key_columns(db_path: Path):
    with news_store.open_db(db_path) as conn:
        def cols(t: str) -> set[str]:
            return {r["name"] for r in conn.execute(f"PRAGMA table_info({t})").fetchall()}

        assert {"video_id", "summary", "bullets_json", "overall_stance",
                "summary_model", "summary_provider", "summary_cost_usd",
                "cost_estimated", "summarized_at"} <= cols("video_reports")
        assert {"id", "video_id", "ticker", "ticker_unverified", "stance",
                "held", "matched_symbol", "cross_ref_status"} <= cols("report_tickers")
        assert {"channel_id", "rolling_summary", "window_n", "updated_at"} <= cols("analyst_views")
        assert {"id", "kind", "investor_code", "derived_summary", "source_url",
                "as_of", "last_checked_at"} <= cols("dataroma_snapshots")
        assert {"job_id", "pipeline", "status", "sources_json", "counts_json", "errors_json",
                "started_at", "ended_at"} <= cols("digest_refresh_jobs")
        assert {"manager_code", "display_name", "sec_cik", "enabled", "priority"} <= cols(
            "dataroma_managers"
        )
        assert {"guid", "manager_code", "filing_quarter", "actions_json"} <= cols(
            "dataroma_activity"
        )
        assert {"manager_code", "filing_quarter", "cusip", "ticker"} <= cols(
            "sec13f_holdings"
        )


@pytest.mark.unit
def test_open_db_idempotent_second_open_keeps_version(db_path: Path):
    with news_store.open_db(db_path) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == news_store.SCHEMA_VERSION
    # Re-open the same file: schema already at version and remains stable.
    with news_store.open_db(db_path) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == news_store.SCHEMA_VERSION


@pytest.mark.unit
def test_transcript_status_check_constraint_rejects_bad_value(db_path: Path):
    with news_store.open_db(db_path) as conn, pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO videos (video_id, transcript_status) VALUES ('v1', 'not_a_status')"
        )


# ---------- report_tickers: two opposite stances for ONE video ----------


@pytest.mark.unit
def test_report_tickers_stores_two_opposite_stances_for_one_video(db_path: Path):
    """One video can hold TWO tickers with OPPOSITE stances (separate rows)."""
    with news_store.open_db(db_path) as conn:
        news_store.upsert_video(conn, video_id="vid-1", channel_id="ch-1", title="Two calls")
        news_store.upsert_report_ticker(
            conn, video_id="vid-1", ticker="AAPL", stance="bullish", held=True
        )
        news_store.upsert_report_ticker(
            conn, video_id="vid-1", ticker="TSLA", stance="bearish", held=False
        )

        rows = news_store.list_report_tickers(conn, "vid-1")
        by_ticker = {r["ticker"]: r for r in rows}
        assert set(by_ticker) == {"AAPL", "TSLA"}
        assert by_ticker["AAPL"]["stance"] == "bullish"
        assert by_ticker["TSLA"]["stance"] == "bearish"
        assert by_ticker["AAPL"]["held"] == 1
        assert by_ticker["TSLA"]["held"] == 0
        assert by_ticker["AAPL"]["cross_ref_status"] == "ok"  # column default


@pytest.mark.unit
def test_report_ticker_upsert_updates_same_video_ticker_in_place(db_path: Path):
    with news_store.open_db(db_path) as conn:
        news_store.upsert_video(conn, video_id="vid-1")
        news_store.upsert_report_ticker(conn, video_id="vid-1", ticker="AAPL", stance="bullish")
        news_store.upsert_report_ticker(conn, video_id="vid-1", ticker="AAPL", stance="neutral")
        rows = news_store.list_report_tickers(conn, "vid-1")
        assert len(rows) == 1
        assert rows[0]["stance"] == "neutral"


@pytest.mark.unit
def test_report_ticker_requires_existing_video_fk(db_path: Path):
    """foreign_keys pragma is ON → a dangling video_id is rejected."""
    with news_store.open_db(db_path) as conn, pytest.raises(sqlite3.IntegrityError):
        news_store.upsert_report_ticker(conn, video_id="ghost", ticker="AAPL", stance="bullish")


@pytest.mark.unit
def test_discovery_and_transcript_updates_preserve_each_others_fields(db_path: Path):
    with news_store.open_db(db_path) as conn:
        assert news_store.insert_discovered_video(
            conn,
            video_id="v1",
            channel_id="channel",
            title="Original title",
            url="https://example.test/v1",
        )
        news_store.update_transcript_state(
            conn,
            video_id="v1",
            transcript_status="ok",
            attempt_count=1,
            next_retry_at=None,
            last_error=None,
            fetched_at="2026-08-12T10:00:00+00:00",
            transcript="Transcript body",
            transcript_type="manual",
            preserve_transcript=False,
        )
        assert not news_store.insert_discovered_video(
            conn,
            video_id="v1",
            channel_id="changed",
            title="Changed title",
            url="https://example.test/changed",
        )
        row = news_store.get_video(conn, "v1")

    assert row["title"] == "Original title"
    assert row["channel_id"] == "channel"
    assert row["transcript"] == "Transcript body"
    assert row["transcript_status"] == "ok"


@pytest.mark.unit
def test_digest_read_model_uses_two_statements_for_any_page_size(db_path: Path):
    with news_store.open_db(db_path) as conn:
        for index in range(5):
            video_id = f"v{index}"
            news_store.upsert_video(
                conn,
                video_id=video_id,
                published_at=f"2026-08-{index + 1:02d}",
            )
            news_store.upsert_video_report(
                conn,
                video_id=video_id,
                summary=f"summary {index}",
                bullets={"status": "ok", "partial": False, "bullets": ["point"]},
            )
            news_store.upsert_report_ticker(conn, video_id=video_id, ticker="AAPL")

        statements: list[str] = []
        conn.set_trace_callback(
            lambda sql: statements.append(sql)
            if sql.lstrip().upper().startswith(("SELECT", "WITH"))
            else None
        )
        total, rows = news_store.list_digest_video_rows(conn, limit=5)
        conn.set_trace_callback(None)

    assert total == 5
    assert len(rows) == 5
    assert len(statements) == 2


# ---------- dataroma dedup on (kind, investor_code, as_of) ----------


@pytest.mark.unit
def test_dataroma_snapshot_duplicate_key_is_noop(db_path: Path):
    with news_store.open_db(db_path) as conn:
        news_store.upsert_dataroma_snapshot(
            conn, kind="most_bought", as_of="2026-07-01",
            derived_summary="buy list v1", source_url="http://x",
        )
        # Second insert on the SAME (kind, investor_code, as_of) is a no-op:
        # neither raises nor duplicates the row.
        news_store.upsert_dataroma_snapshot(
            conn, kind="most_bought", as_of="2026-07-01",
            derived_summary="buy list v1", source_url="http://x",
        )
        n = conn.execute("SELECT COUNT(*) FROM dataroma_snapshots").fetchone()[0]
        assert n == 1

        # A different as_of is a distinct snapshot (key discriminates).
        news_store.upsert_dataroma_snapshot(
            conn, kind="most_bought", as_of="2026-07-02", derived_summary="buy list v2",
        )
        assert conn.execute("SELECT COUNT(*) FROM dataroma_snapshots").fetchone()[0] == 2

        # Aggregates use the '_AGG_' sentinel investor_code (non-null so the
        # UNIQUE key dedupes correctly).
        rows = news_store.list_dataroma_snapshots(conn, kind="most_bought")
        assert all(r["investor_code"] == "_AGG_" for r in rows)


@pytest.mark.unit
def test_dataroma_snapshot_investor_scoped_distinct_from_aggregate(db_path: Path):
    with news_store.open_db(db_path) as conn:
        news_store.upsert_dataroma_snapshot(
            conn, kind="investor", investor_code="BRK", as_of="2026-07-01", derived_summary="buffett"
        )
        news_store.upsert_dataroma_snapshot(
            conn, kind="investor", investor_code="GATES", as_of="2026-07-01", derived_summary="gates"
        )
        rows = news_store.list_dataroma_snapshots(conn, kind="investor")
        assert {r["investor_code"] for r in rows} == {"BRK", "GATES"}


# ---------- DigestRefreshJob lifecycle ----------


@pytest.mark.unit
def test_create_refresh_job_returns_queued_job(db_path: Path):
    with news_store.open_db(db_path) as conn:
        job_id = news_store.create_refresh_job(conn, ["youtube", "dataroma"])
        assert isinstance(job_id, str) and job_id
        job = news_store.get_refresh_job(conn, job_id)
        assert job is not None
        assert job["status"] == "queued"
        assert json.loads(job["sources_json"]) == ["youtube", "dataroma"]
        assert job["started_at"] is None


@pytest.mark.unit
def test_second_concurrent_refresh_is_rejected(db_path: Path):
    """A second refresh while one is queued/running raises RefreshInProgressError."""
    with news_store.open_db(db_path) as conn:
        news_store.create_refresh_job(conn, ["youtube"])
        with pytest.raises(news_store.RefreshInProgressError):
            news_store.create_refresh_job(conn, ["youtube"])


@pytest.mark.unit
def test_different_refresh_pipelines_can_run_concurrently(db_path: Path):
    with news_store.open_db(db_path) as conn:
        youtube_job = news_store.create_refresh_job(
            conn,
            ["youtube"],
            pipeline="youtube",
        )
        superinvestor_job = news_store.create_refresh_job(
            conn,
            ["dataroma_rss"],
            pipeline="superinvestors",
        )

        assert youtube_job != superinvestor_job
        assert news_store.get_refresh_job(conn, youtube_job)["pipeline"] == "youtube"
        assert (
            news_store.get_refresh_job(conn, superinvestor_job)["pipeline"]
            == "superinvestors"
        )


@pytest.mark.unit
def test_second_refresh_rejected_while_first_is_running(db_path: Path):
    with news_store.open_db(db_path) as conn:
        j1 = news_store.create_refresh_job(conn, ["youtube"])
        assert news_store.claim_refresh_job(conn, j1) is True  # queued -> running
        with pytest.raises(news_store.RefreshInProgressError):
            news_store.create_refresh_job(conn, ["youtube"])


@pytest.mark.unit
def test_refresh_dedup_releases_after_terminal_state(db_path: Path):
    with news_store.open_db(db_path) as conn:
        j1 = news_store.create_refresh_job(conn, ["youtube"])
        news_store.update_refresh_job(conn, j1, status="done")
        # First is done → a fresh refresh is allowed.
        j2 = news_store.create_refresh_job(conn, ["youtube"])
        assert j2 != j1


@pytest.mark.unit
def test_claim_refresh_job_is_atomic_and_single_winner(db_path: Path):
    with news_store.open_db(db_path) as conn:
        job_id = news_store.create_refresh_job(conn, ["youtube"])
        assert news_store.claim_refresh_job(conn, job_id) is True
        # Second claim loses the race — the job is no longer 'queued'.
        assert news_store.claim_refresh_job(conn, job_id) is False
        job = news_store.get_refresh_job(conn, job_id)
        assert job["status"] == "running"
        assert job["started_at"] is not None


@pytest.mark.unit
def test_claim_unknown_job_returns_false(db_path: Path):
    with news_store.open_db(db_path) as conn:
        assert news_store.claim_refresh_job(conn, "nope") is False


@pytest.mark.unit
def test_update_refresh_job_writes_counts_errors_status(db_path: Path):
    with news_store.open_db(db_path) as conn:
        job_id = news_store.create_refresh_job(conn, ["youtube"])
        news_store.claim_refresh_job(conn, job_id)
        news_store.update_refresh_job(
            conn, job_id,
            status="done",
            counts={"youtube": 12, "dataroma": 3},
            errors={"youtube": []},
        )
        job = news_store.get_refresh_job(conn, job_id)
        assert job["status"] == "done"
        assert json.loads(job["counts_json"]) == {"youtube": 12, "dataroma": 3}
        assert json.loads(job["errors_json"]) == {"youtube": []}
        assert job["ended_at"] is not None  # auto-stamped on terminal status


@pytest.mark.unit
def test_update_refresh_job_partial_counts_only(db_path: Path):
    with news_store.open_db(db_path) as conn:
        job_id = news_store.create_refresh_job(conn, ["youtube"])
        news_store.claim_refresh_job(conn, job_id)
        news_store.update_refresh_job(conn, job_id, counts={"youtube": 5})
        job = news_store.get_refresh_job(conn, job_id)
        # Status untouched (still running), counts written, no premature end stamp.
        assert job["status"] == "running"
        assert json.loads(job["counts_json"]) == {"youtube": 5}
        assert job["ended_at"] is None


@pytest.mark.unit
def test_get_refresh_job_missing_returns_none(db_path: Path):
    with news_store.open_db(db_path) as conn:
        assert news_store.get_refresh_job(conn, "nope") is None


@pytest.mark.unit
def test_cancel_refresh_job_noop_semantics(db_path: Path):
    """Cancel flips a still-queued job to 'error'; second call is a safe no-op."""
    with news_store.open_db(db_path) as conn:
        job_id = news_store.create_refresh_job(conn, ["youtube"])
        assert news_store.cancel_refresh_job(conn, job_id) is True
        job = news_store.get_refresh_job(conn, job_id)
        assert job["status"] == "error"
        assert job["errors_json"] is not None
        # Calling again is a safe no-op (already 'error', not 'queued').
        assert news_store.cancel_refresh_job(conn, job_id) is False
        # A cancelled (error) job frees the dedup slot.
        j2 = news_store.create_refresh_job(conn, ["youtube"])
        assert j2 != job_id


@pytest.mark.unit
def test_cancel_running_job_is_noop_false(db_path: Path):
    with news_store.open_db(db_path) as conn:
        job_id = news_store.create_refresh_job(conn, ["youtube"])
        news_store.claim_refresh_job(conn, job_id)  # queued -> running
        # No-op cancel only affects queued jobs; running is left untouched.
        assert news_store.cancel_refresh_job(conn, job_id) is False
        assert news_store.get_refresh_job(conn, job_id)["status"] == "running"


@pytest.mark.unit
def test_cancel_unknown_job_returns_false(db_path: Path):
    with news_store.open_db(db_path) as conn:
        assert news_store.cancel_refresh_job(conn, "nope") is False


# ---------- videos + reports + analyst views basic upsert/get ----------


@pytest.mark.unit
def test_upsert_and_get_video_roundtrip(db_path: Path):
    with news_store.open_db(db_path) as conn:
        news_store.upsert_video(
            conn, video_id="v1", channel_id="c1", channel_name="Chan",
            title="Hi", published_at="2026-07-01T00:00:00Z", url="http://y",
            transcript_status="pending",
        )
        v = news_store.get_video(conn, "v1")
        assert v is not None
        assert v["channel_id"] == "c1"
        assert v["transcript_status"] == "pending"
        assert v["attempt_count"] == 0  # column default
        assert news_store.get_video(conn, "missing") is None


@pytest.mark.unit
def test_upsert_video_updates_in_place(db_path: Path):
    with news_store.open_db(db_path) as conn:
        news_store.upsert_video(conn, video_id="v1", title="old", transcript_status="pending")
        news_store.upsert_video(
            conn, video_id="v1", title="new", transcript_status="ok", transcript="text"
        )
        rows = news_store.list_videos(conn)
        assert len(rows) == 1
        assert rows[0]["title"] == "new"
        assert rows[0]["transcript_status"] == "ok"
        assert rows[0]["transcript"] == "text"


@pytest.mark.unit
def test_list_videos_filters_by_channel_and_status_ordered_desc(db_path: Path):
    with news_store.open_db(db_path) as conn:
        news_store.upsert_video(conn, video_id="v1", channel_id="c1", published_at="2026-07-03", transcript_status="ok")
        news_store.upsert_video(conn, video_id="v2", channel_id="c1", published_at="2026-07-01", transcript_status="pending")
        news_store.upsert_video(conn, video_id="v3", channel_id="c2", published_at="2026-07-02", transcript_status="ok")

        c1 = news_store.list_videos(conn, channel_id="c1")
        assert {r["video_id"] for r in c1} == {"v1", "v2"}
        # Ordered by published_at DESC.
        assert [r["video_id"] for r in c1] == ["v1", "v2"]

        oks = news_store.list_videos(conn, transcript_status="ok")
        assert {r["video_id"] for r in oks} == {"v1", "v3"}


@pytest.mark.unit
def test_upsert_video_report_roundtrip(db_path: Path):
    with news_store.open_db(db_path) as conn:
        news_store.upsert_video(conn, video_id="v1")
        news_store.upsert_video_report(
            conn, video_id="v1", summary="s", bullets=["a", "b"],
            overall_stance="bullish", cost_estimated=True, summary_cost_usd=0.01,
        )
        row = conn.execute("SELECT * FROM video_reports WHERE video_id='v1'").fetchone()
        assert row["summary"] == "s"
        assert json.loads(row["bullets_json"]) == ["a", "b"]
        assert row["overall_stance"] == "bullish"
        assert row["cost_estimated"] == 1


@pytest.mark.unit
def test_upsert_and_get_analyst_view(db_path: Path):
    with news_store.open_db(db_path) as conn:
        news_store.upsert_analyst_view(conn, channel_id="c1", rolling_summary="sum", window_n=10)
        v = news_store.get_analyst_view(conn, "c1")
        assert v is not None
        assert v["rolling_summary"] == "sum"
        assert v["window_n"] == 10
        # Upsert in place on channel_id PK.
        news_store.upsert_analyst_view(conn, channel_id="c1", rolling_summary="sum2", window_n=20)
        v2 = news_store.get_analyst_view(conn, "c1")
        assert v2["rolling_summary"] == "sum2"
        assert v2["window_n"] == 20
        assert news_store.get_analyst_view(conn, "none") is None
