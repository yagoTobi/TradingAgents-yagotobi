"""Tests for the analyses SQLite store schema migrations.

Focus is the v2 -> v3 forward-only migration that adds the in-flight progress
snapshot columns (``progress_json``, ``progress_updated_at``) to the
``analyses`` table: fresh installs get them via ``_SCHEMA_SQL``; existing v2
DBs gain them via idempotent ``ALTER TABLE`` guarded by ``if current < 3``.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from tradingagents.storage import analysis_store


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "analyses.db"


def _analyses_columns(conn) -> dict[str, str]:
    return {
        r["name"]: r["type"]
        for r in conn.execute("PRAGMA table_info(analyses)").fetchall()
    }


def _seed_v2_db(path: Path) -> tuple[str, dict]:
    """Materialise a genuine v2-shaped analyses DB with one fully-populated row.

    Builds the current v3 schema, then drops the two v3 columns and rewinds
    ``user_version`` to 2 so the row is written by the exact pre-v3 column set
    (byte-for-byte what a real v2 DB held). Returns ``(run_id, row_before)``.
    """
    started_at = 1700000000.0
    completed_at = 1700003600.0
    run_id = analysis_store.make_run_id("AAPL", "2026-01-15", started_at)
    with analysis_store.open_db(path) as conn:
        conn.execute("ALTER TABLE analyses DROP COLUMN progress_json")
        conn.execute("ALTER TABLE analyses DROP COLUMN progress_updated_at")
        conn.execute("PRAGMA user_version = 2")

        cols = {r["name"] for r in conn.execute("PRAGMA table_info(analyses)").fetchall()}
        assert "progress_json" not in cols
        assert "progress_updated_at" not in cols
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 2

        analysis_store.record_run_started(
            conn,
            run_id=run_id,
            ticker="AAPL",
            trade_date="2026-01-15",
            started_at=started_at,
            job_id="job-1",
            source="web",
            llm_provider="openai",
            deep_think_llm="gpt-5.5",
            quick_think_llm="gpt-5.4-mini",
            analysts=["market", "news"],
            research_depth=3,
            output_language="en",
        )
        analysis_store.record_run_completed(
            conn,
            run_id=run_id,
            completed_at=completed_at,
            rating_raw="BUY",
            decision_bucket="BUY",
            price_target=250.5,
            horizon_days_min=30,
            horizon_days_max=90,
            horizon_raw="30-90d",
            llm_calls=12,
            tool_calls=5,
            tokens_in=1000,
            tokens_out=2000,
            state_log_path="/tmp/log.jsonl",
            reports_dir="/tmp/reports",
            pretty_report_dir="/tmp/pretty",
            state_summary={"final": "summary"},
            cost_usd=1.23,
        )
        row_before = dict(
            conn.execute("SELECT * FROM analyses WHERE run_id = ?", (run_id,)).fetchone()
        )
    return run_id, row_before


@pytest.mark.unit
def test_fresh_install_has_progress_columns_at_v3(db_path: Path):
    """A fresh DB is created at v3 with both progress columns from _SCHEMA_SQL."""
    assert analysis_store.SCHEMA_VERSION == 3
    with analysis_store.open_db(db_path) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 3
        cols = _analyses_columns(conn)
        assert cols["progress_json"] == "TEXT"
        assert cols["progress_updated_at"] == "INTEGER"


@pytest.mark.unit
def test_v2_db_migrates_in_place_without_data_loss(db_path: Path):
    """An existing v2 DB upgrades to v3 in place: new columns added (NULL),
    every pre-existing column value byte-identical."""
    run_id, before = _seed_v2_db(db_path)

    with analysis_store.open_db(db_path) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 3
        cols = _analyses_columns(conn)
        assert cols["progress_json"] == "TEXT"
        assert cols["progress_updated_at"] == "INTEGER"
        after = dict(
            conn.execute("SELECT * FROM analyses WHERE run_id = ?", (run_id,)).fetchone()
        )

    assert after["progress_json"] is None
    assert after["progress_updated_at"] is None
    for key, value in before.items():
        assert after[key] == value, f"column {key} changed: {value!r} -> {after[key]!r}"


@pytest.mark.unit
def test_migration_is_idempotent_on_repeated_init(db_path: Path):
    """Re-running the migration is a no-op: the version guard short-circuits,
    and forcing the ALTER path on columns that already exist does not raise
    or duplicate columns."""
    run_id, _ = _seed_v2_db(db_path)

    with analysis_store.open_db(db_path) as conn:
        analysis_store._init_schema(conn)

        conn.execute("PRAGMA user_version = 2")
        analysis_store._init_schema(conn)

        cols = [r["name"] for r in conn.execute("PRAGMA table_info(analyses)").fetchall()]
        assert cols.count("progress_json") == 1
        assert cols.count("progress_updated_at") == 1
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 3
        assert (
            conn.execute("SELECT run_id FROM analyses WHERE run_id = ?", (run_id,)).fetchone()
            is not None
        )


@pytest.mark.unit
def test_existing_v3_db_untouched_by_reinit(db_path: Path):
    """Re-initialising a DB already at v3 leaves schema, data, and version intact."""
    started_at = 1700000000.0
    run_id = analysis_store.make_run_id("MSFT", "2026-02-20", started_at)

    with analysis_store.open_db(db_path) as conn:
        analysis_store.record_run_started(
            conn,
            run_id=run_id,
            ticker="MSFT",
            trade_date="2026-02-20",
            started_at=started_at,
        )
        before_row = dict(
            conn.execute("SELECT * FROM analyses WHERE run_id = ?", (run_id,)).fetchone()
        )
        before_cols = _analyses_columns(conn)
        before_ver = conn.execute("PRAGMA user_version").fetchone()[0]

        analysis_store._init_schema(conn)

        after_row = dict(
            conn.execute("SELECT * FROM analyses WHERE run_id = ?", (run_id,)).fetchone()
        )
        after_cols = _analyses_columns(conn)
        after_ver = conn.execute("PRAGMA user_version").fetchone()[0]

    assert before_ver == 3
    assert after_ver == 3
    assert after_cols == before_cols
    assert after_row == before_row


@pytest.mark.unit
def test_run_ids_do_not_collide_within_the_same_second():
    first = analysis_store.make_run_id("AAPL", "2026-01-15", 1700000000.000001)
    second = analysis_store.make_run_id("AAPL", "2026-01-15", 1700000000.000002)
    assert first != second


@pytest.mark.unit
def test_start_does_not_replace_an_existing_run(db_path: Path):
    with analysis_store.open_db(db_path) as conn:
        analysis_store.record_run_started(
            conn,
            run_id="R1",
            ticker="AAPL",
            trade_date="2026-01-15",
            started_at=1700000000.0,
        )
        with pytest.raises(sqlite3.IntegrityError):
            analysis_store.record_run_started(
                conn,
                run_id="R1",
                ticker="MSFT",
                trade_date="2026-01-16",
                started_at=1700000001.0,
            )
        assert analysis_store.get_run(conn, "R1")["ticker"] == "AAPL"


@pytest.mark.unit
def test_completion_requires_a_started_run(db_path: Path):
    with (
        analysis_store.open_db(db_path) as conn,
        pytest.raises(LookupError, match="unknown analysis run"),
    ):
        analysis_store.record_run_completed(
            conn,
            run_id="missing",
            completed_at=1700003600.0,
            rating_raw=None,
            decision_bucket=None,
            price_target=None,
            horizon_days_min=None,
            horizon_days_max=None,
            horizon_raw=None,
            llm_calls=0,
            tool_calls=0,
            tokens_in=0,
            tokens_out=0,
            state_log_path=None,
            reports_dir=None,
            pretty_report_dir=None,
            state_summary=None,
        )
