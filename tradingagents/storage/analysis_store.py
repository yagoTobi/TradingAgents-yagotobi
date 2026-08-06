"""SQLite-backed index over filesystem-canonical analysis runs.

Filesystem stays the source of truth for full report payloads; this DB stores
metadata + extracted structured fields + path pointers, enabling indexed
queries (``ticker``, ``decision_bucket``, ``trade_date`` range) and a future
portfolio orchestration layer.

Design notes:
- Pure stdlib ``sqlite3``. No ORM. Connection per call, ``WAL`` mode for
  read-during-write.
- Run identity uses a human-readable composite ``{TICKER}_{YYYY-MM-DD}_{epoch}``
  PK, so ``ls`` of the table is greppable.
- Schema versioned via ``PRAGMA user_version``; ``init_schema`` is idempotent.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from tradingagents.storage.sqlite_base import open_sqlite

SCHEMA_VERSION = 3


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS analyses (
  run_id              TEXT PRIMARY KEY,
  job_id              TEXT,
  ticker              TEXT NOT NULL,
  trade_date          TEXT NOT NULL,
  started_at          INTEGER NOT NULL,
  completed_at        INTEGER,
  duration_seconds    REAL,
  status              TEXT NOT NULL,
  rating_raw          TEXT,
  decision_bucket     TEXT,
  price_target        REAL,
  horizon_days_min    INTEGER,
  horizon_days_max    INTEGER,
  horizon_raw         TEXT,
  llm_provider        TEXT,
  deep_think_llm      TEXT,
  quick_think_llm     TEXT,
  analysts_json       TEXT,
  research_depth      INTEGER,
  output_language     TEXT,
  source              TEXT,
  llm_calls           INTEGER DEFAULT 0,
  tool_calls          INTEGER DEFAULT 0,
  tokens_in           INTEGER DEFAULT 0,
  tokens_out          INTEGER DEFAULT 0,
  cost_usd            REAL DEFAULT 0,
  state_log_path      TEXT,
  reports_dir         TEXT,
  pretty_report_dir   TEXT,
  state_summary_json  TEXT,
  progress_json       TEXT,
  progress_updated_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_analyses_ticker          ON analyses(ticker);
CREATE INDEX IF NOT EXISTS idx_analyses_trade_date      ON analyses(trade_date);
CREATE INDEX IF NOT EXISTS idx_analyses_decision_bucket ON analyses(decision_bucket);
CREATE INDEX IF NOT EXISTS idx_analyses_started_at      ON analyses(started_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS idx_analyses_natural  ON analyses(ticker, trade_date, started_at);

CREATE TABLE IF NOT EXISTS outcomes (
  run_id              TEXT PRIMARY KEY REFERENCES analyses(run_id) ON DELETE CASCADE,
  evaluated_at        INTEGER NOT NULL,
  horizon_days        INTEGER NOT NULL,
  entry_price         REAL,
  exit_price          REAL,
  return_pct          REAL,
  benchmark_return    REAL,
  sector_return       REAL,
  sector_etf          TEXT,
  alpha_vs_market     REAL,
  alpha_vs_sector     REAL,
  earnings_in_window  INTEGER DEFAULT 0,
  major_news_count    INTEGER DEFAULT 0,
  was_correct         INTEGER
);

CREATE TABLE IF NOT EXISTS portfolios (
  portfolio_id        TEXT PRIMARY KEY,
  name                TEXT NOT NULL,
  base_currency       TEXT DEFAULT 'USD',
  created_at          INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS portfolio_holdings (
  portfolio_id        TEXT NOT NULL REFERENCES portfolios(portfolio_id) ON DELETE CASCADE,
  ticker              TEXT NOT NULL,
  weight              REAL,
  cost_basis          REAL,
  PRIMARY KEY (portfolio_id, ticker)
);
CREATE TABLE IF NOT EXISTS portfolio_runs (
  portfolio_run_id    TEXT PRIMARY KEY,
  portfolio_id        TEXT NOT NULL REFERENCES portfolios(portfolio_id) ON DELETE CASCADE,
  ran_at              INTEGER NOT NULL,
  constituent_runs    TEXT NOT NULL,
  rollup_json         TEXT
);
"""


def _default_db_path() -> Path:
    override = os.environ.get("TRADINGAGENTS_DB_PATH")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".tradingagents" / "db" / "analyses.db"


def make_run_id(ticker: str, trade_date: str, started_at: float) -> str:
    """Build the canonical human-readable run ID.

    Uses ``int(started_at)`` so two runs with the same ticker+trade_date+second
    can collide (vanishingly rare for a single user) — natural-key UNIQUE
    constraint on ``(ticker, trade_date, started_at)`` will surface any clash.
    """
    safe_ticker = ticker.upper().replace("/", "_")
    return f"{safe_ticker}_{trade_date}_{int(started_at)}"


@contextmanager
def open_db(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Open a connection with sane pragmas; init schema on first use."""
    with open_sqlite(path, _default_db_path, _init_schema) as conn:
        yield conn


def _init_schema(conn: sqlite3.Connection) -> None:
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    if current >= SCHEMA_VERSION:
        return
    conn.executescript(_SCHEMA_SQL)
    if current < 2:
        # Older DBs were created before cost_usd existed; add it idempotently.
        try:  # noqa: SIM105  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            conn.execute("ALTER TABLE analyses ADD COLUMN cost_usd REAL DEFAULT 0")
        except sqlite3.OperationalError:
            pass  # column already present (fresh install via _SCHEMA_SQL above)
    if current < 3:
        # v2 DBs predate the in-flight progress snapshot columns; add them
        # idempotently (fresh installs already have them via _SCHEMA_SQL above).
        try:  # noqa: SIM105  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            conn.execute("ALTER TABLE analyses ADD COLUMN progress_json TEXT")
        except sqlite3.OperationalError:
            pass  # column already present (fresh install via _SCHEMA_SQL above)
        try:  # noqa: SIM105  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            conn.execute("ALTER TABLE analyses ADD COLUMN progress_updated_at INTEGER")
        except sqlite3.OperationalError:
            pass  # column already present (fresh install via _SCHEMA_SQL above)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


# ---------- write API ----------


def record_run_started(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    ticker: str,
    trade_date: str,
    started_at: float,
    job_id: str | None = None,
    source: str = "web",
    llm_provider: str | None = None,
    deep_think_llm: str | None = None,
    quick_think_llm: str | None = None,
    analysts: list[str] | None = None,
    research_depth: int | None = None,
    output_language: str | None = None,
) -> None:
    """Insert a run row in the ``running`` state, keyed by ``run_id`` and linked to ``job_id``."""
    conn.execute(
        """
        INSERT OR REPLACE INTO analyses (
            run_id, job_id, ticker, trade_date, started_at, status,
            llm_provider, deep_think_llm, quick_think_llm,
            analysts_json, research_depth, output_language, source
        ) VALUES (?, ?, ?, ?, ?, 'running', ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id, job_id, ticker, trade_date, int(started_at),
            llm_provider, deep_think_llm, quick_think_llm,
            json.dumps(analysts or []), research_depth, output_language, source,
        ),
    )


def record_run_completed(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    completed_at: float,
    rating_raw: str | None,
    decision_bucket: str | None,
    price_target: float | None,
    horizon_days_min: int | None,
    horizon_days_max: int | None,
    horizon_raw: str | None,
    llm_calls: int,
    tool_calls: int,
    tokens_in: int,
    tokens_out: int,
    state_log_path: str | None,
    reports_dir: str | None,
    pretty_report_dir: str | None,
    state_summary: dict | None,
    cost_usd: float = 0.0,
) -> None:
    """Finalise a run: store the decision, horizon, token/cost metrics, report paths, and computed duration."""
    row = conn.execute(
        "SELECT started_at FROM analyses WHERE run_id = ?", (run_id,)
    ).fetchone()
    duration = None
    if row is not None and row["started_at"] is not None:
        duration = max(0.0, completed_at - float(row["started_at"]))

    conn.execute(
        """
        UPDATE analyses SET
            completed_at = ?,
            duration_seconds = ?,
            status = 'completed',
            rating_raw = ?,
            decision_bucket = ?,
            price_target = ?,
            horizon_days_min = ?,
            horizon_days_max = ?,
            horizon_raw = ?,
            llm_calls = ?,
            tool_calls = ?,
            tokens_in = ?,
            tokens_out = ?,
            cost_usd = ?,
            state_log_path = ?,
            reports_dir = ?,
            pretty_report_dir = ?,
            state_summary_json = ?
        WHERE run_id = ?
        """,
        (
            int(completed_at), duration,
            rating_raw, decision_bucket, price_target,
            horizon_days_min, horizon_days_max, horizon_raw,
            llm_calls, tool_calls, tokens_in, tokens_out, float(cost_usd),
            state_log_path, reports_dir, pretty_report_dir,
            json.dumps(state_summary) if state_summary else None,
            run_id,
        ),
    )


def record_run_failed(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    failed_at: float,
    status: str = "error",
) -> None:
    """Mark a run as failed/cancelled. ``status`` is 'error' or 'cancelled'."""
    if status not in ("error", "cancelled"):
        raise ValueError(f"invalid failure status: {status!r}")
    conn.execute(
        """
        UPDATE analyses SET completed_at = ?, status = ?
        WHERE run_id = ?
        """,
        (int(failed_at), status, run_id),
    )


def update_run_progress(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    progress_json: str,
    progress_updated_at: float,
) -> None:
    """Overwrite the single mutable in-flight progress snapshot for a run.

    Per design decision D2 this is a snapshot (not an event log): one JSON blob
    per run, replaced on every write. ``progress_updated_at`` is epoch seconds.
    """
    conn.execute(
        "UPDATE analyses SET progress_json = ?, progress_updated_at = ? WHERE run_id = ?",
        (progress_json, int(progress_updated_at), run_id),
    )


def reconcile_orphaned_runs(
    conn: sqlite3.Connection,
    *,
    live_job_ids: Iterable[str],
) -> int:
    """Mark orphaned in-flight rows as ``interrupted``; return rows updated.

    A row is orphaned when its ``status`` is still ``running``/``queued`` but no
    live in-memory job owns it — i.e. its ``job_id`` is absent from
    ``live_job_ids`` (or NULL). Called once at process startup: after a restart
    the in-memory ``JobManager`` is empty, so every previously-running row is
    orphaned and gets flipped to ``interrupted``.
    """
    live = [j for j in (live_job_ids or []) if j]
    if live:
        placeholders = ",".join("?" for _ in live)
        cur = conn.execute(
            "UPDATE analyses SET status = 'interrupted' "
            "WHERE status IN ('running', 'queued') "
            f"AND (job_id IS NULL OR job_id NOT IN ({placeholders}))",
            live,
        )
    else:
        cur = conn.execute(
            "UPDATE analyses SET status = 'interrupted' "
            "WHERE status IN ('running', 'queued')"
        )
    return cur.rowcount


def upsert_full_run(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    ticker: str,
    trade_date: str,
    started_at: float,
    completed_at: float | None,
    status: str,
    rating_raw: str | None = None,
    decision_bucket: str | None = None,
    price_target: float | None = None,
    horizon_days_min: int | None = None,
    horizon_days_max: int | None = None,
    horizon_raw: str | None = None,
    llm_provider: str | None = None,
    deep_think_llm: str | None = None,
    quick_think_llm: str | None = None,
    analysts: list[str] | None = None,
    research_depth: int | None = None,
    output_language: str | None = None,
    source: str = "backfill",
    llm_calls: int = 0,
    tool_calls: int = 0,
    tokens_in: int = 0,
    tokens_out: int = 0,
    state_log_path: str | None = None,
    reports_dir: str | None = None,
    pretty_report_dir: str | None = None,
    state_summary: dict | None = None,
    job_id: str | None = None,
    cost_usd: float = 0.0,
) -> None:
    """Single-shot upsert used by the backfill path (no started/completed split)."""
    duration = None
    if completed_at is not None and started_at is not None:
        duration = max(0.0, completed_at - started_at)

    conn.execute(
        """
        INSERT OR REPLACE INTO analyses (
            run_id, job_id, ticker, trade_date, started_at, completed_at,
            duration_seconds, status,
            rating_raw, decision_bucket, price_target,
            horizon_days_min, horizon_days_max, horizon_raw,
            llm_provider, deep_think_llm, quick_think_llm,
            analysts_json, research_depth, output_language, source,
            llm_calls, tool_calls, tokens_in, tokens_out, cost_usd,
            state_log_path, reports_dir, pretty_report_dir, state_summary_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id, job_id, ticker, trade_date,
            int(started_at), int(completed_at) if completed_at else None,
            duration, status,
            rating_raw, decision_bucket, price_target,
            horizon_days_min, horizon_days_max, horizon_raw,
            llm_provider, deep_think_llm, quick_think_llm,
            json.dumps(analysts or []), research_depth, output_language, source,
            llm_calls, tool_calls, tokens_in, tokens_out, float(cost_usd),
            state_log_path, reports_dir, pretty_report_dir,
            json.dumps(state_summary) if state_summary else None,
        ),
    )


def attach_outcome(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    horizon_days: int,
    entry_price: float | None,
    exit_price: float | None,
    return_pct: float | None,
    benchmark_return: float | None,
    sector_return: float | None,
    sector_etf: str | None,
    alpha_vs_market: float | None,
    alpha_vs_sector: float | None,
    earnings_in_window: int,
    major_news_count: int,
    was_correct: int | None,
) -> None:
    """Insert or replace the realised-outcome row (returns, alpha, correctness) for ``run_id``."""
    conn.execute(
        """
        INSERT OR REPLACE INTO outcomes (
            run_id, evaluated_at, horizon_days,
            entry_price, exit_price, return_pct,
            benchmark_return, sector_return, sector_etf,
            alpha_vs_market, alpha_vs_sector,
            earnings_in_window, major_news_count, was_correct
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id, int(time.time()), horizon_days,
            entry_price, exit_price, return_pct,
            benchmark_return, sector_return, sector_etf,
            alpha_vs_market, alpha_vs_sector,
            earnings_in_window, major_news_count, was_correct,
        ),
    )


# ---------- read API ----------


def list_runs(
    conn: sqlite3.Connection,
    *,
    ticker: str | None = None,
    decision_bucket: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict]:
    """Return runs newest-first joined with their outcomes, filtered by ticker/bucket/date window and paged."""
    where: list[str] = []
    params: list[Any] = []
    if ticker:
        where.append("ticker = ?")
        params.append(ticker.upper())
    if decision_bucket:
        where.append("decision_bucket = ?")
        params.append(decision_bucket.upper())
    if from_date:
        where.append("trade_date >= ?")
        params.append(from_date)
    if to_date:
        where.append("trade_date <= ?")
        params.append(to_date)

    sql = """
        SELECT a.*,
               o.return_pct, o.alpha_vs_market, o.alpha_vs_sector,
               o.was_correct, o.horizon_days AS outcome_horizon_days
          FROM analyses a
          LEFT JOIN outcomes o ON o.run_id = a.run_id
    """
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY started_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def get_run(conn: sqlite3.Connection, run_id: str) -> dict | None:
    """Return one run joined with its outcome for ``run_id``, or ``None`` if unknown."""
    row = conn.execute(
        """
        SELECT a.*,
               o.return_pct, o.alpha_vs_market, o.alpha_vs_sector,
               o.was_correct, o.horizon_days AS outcome_horizon_days,
               o.entry_price, o.exit_price, o.evaluated_at
          FROM analyses a
          LEFT JOIN outcomes o ON o.run_id = a.run_id
         WHERE a.run_id = ?
        """,
        (run_id,),
    ).fetchone()
    return dict(row) if row else None


def get_run_by_key(
    conn: sqlite3.Connection, ticker: str, trade_date: str
) -> dict | None:
    """Most recent run for a given ticker+trade_date (back-compat URL pattern)."""
    row = conn.execute(
        """
        SELECT a.*,
               o.return_pct, o.alpha_vs_market, o.alpha_vs_sector,
               o.was_correct, o.horizon_days AS outcome_horizon_days,
               o.entry_price, o.exit_price, o.evaluated_at
          FROM analyses a
          LEFT JOIN outcomes o ON o.run_id = a.run_id
         WHERE a.ticker = ? AND a.trade_date = ?
         ORDER BY a.started_at DESC
         LIMIT 1
        """,
        (ticker.upper(), trade_date),
    ).fetchone()
    return dict(row) if row else None


def get_run_by_job_id(conn: sqlite3.Connection, job_id: str) -> dict | None:
    """Resolve the most recent run for an in-memory ``job_id``.

    The web layer keys its HTTP routes on the ``job_id`` (the per-process
    JobManager handle), while this table's PK is the storage ``run_id``. When a
    job is absent from memory — a restarted backend or a cross-replica miss —
    the routers fall back to this lookup on the ``job_id`` column. One job maps
    to one run row; ``ORDER BY`` keeps the result deterministic even if a
    ``job_id`` were ever reused.
    """
    row = conn.execute(
        """
        SELECT a.*,
               o.return_pct, o.alpha_vs_market, o.alpha_vs_sector,
               o.was_correct, o.horizon_days AS outcome_horizon_days,
               o.entry_price, o.exit_price, o.evaluated_at
          FROM analyses a
          LEFT JOIN outcomes o ON o.run_id = a.run_id
         WHERE a.job_id = ?
         ORDER BY a.started_at DESC
         LIMIT 1
        """,
        (job_id,),
    ).fetchone()
    return dict(row) if row else None


def runs_needing_outcomes(
    conn: sqlite3.Connection,
    *,
    today_unix: int | None = None,
    default_horizon_days: int = 30,
    refresh: bool = False,
) -> list[dict]:
    """Return rows whose horizon has elapsed and either lack outcomes or
    should be refreshed. Used by ``evaluate.py``.
    """
    today_unix = today_unix or int(time.time())
    rows = conn.execute(
        """
        SELECT a.run_id, a.ticker, a.trade_date,
               COALESCE(a.horizon_days_min, ?) AS effective_horizon,
               o.run_id IS NOT NULL AS has_outcome
          FROM analyses a
          LEFT JOIN outcomes o ON o.run_id = a.run_id
         WHERE a.status = 'completed'
        """,
        (default_horizon_days,),
    ).fetchall()

    eligible: list[dict] = []
    for r in rows:
        # Compute trade_date + horizon as unix sec.
        try:
            ts = time.mktime(time.strptime(r["trade_date"], "%Y-%m-%d"))
        except ValueError:
            continue
        ripe_at = ts + (r["effective_horizon"] or default_horizon_days) * 86400
        if today_unix < ripe_at:
            continue
        if r["has_outcome"] and not refresh:
            continue
        eligible.append(dict(r))
    return eligible


# ---------- thin wrapper class for callers that prefer OO ----------


class AnalysisStore:
    """Optional stateful wrapper around an open connection."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path or _default_db_path()

    @contextmanager
    def conn(self) -> Iterator[sqlite3.Connection]:
        """Yield an open connection to the analyses database as a context manager."""
        with open_db(self._path) as c:
            yield c
