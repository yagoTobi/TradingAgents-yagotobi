"""SQLite-backed store for the news/digest ingestion plane (cockpit M3).

Persists YouTube analyst-video transcripts + summaries, per-ticker stance
rows, rolling per-channel analyst views, derived Dataroma snapshots, and the
``DigestRefreshJob`` state machine that orchestrates a refresh.

Design notes (mirrors :mod:`tradingagents.storage.analysis_store` and
:mod:`tradingagents.storage.ledger_store`):

- Pure stdlib ``sqlite3``. No ORM, no cloud backend. Connection-per-call
  context manager, ``WAL`` mode for read-during-write, ``foreign_keys = ON``.
- Free-function API (not a class): downstream ingestion tasks import and call
  these directly.
- Schema versioned via ``PRAGMA user_version``; ``_init_schema`` is idempotent
  and create-on-first-run.
- Idempotent writes: ``INSERT OR IGNORE`` / ``ON CONFLICT ... DO UPDATE`` /
  ``ON CONFLICT ... DO NOTHING`` so re-ingesting the same source is safe.
- SQLite has no ENUM: closed value sets use ``TEXT`` + ``CHECK(col IN (...))``.
- No nullable columns participate in a ``UNIQUE`` key (SQL NULLs compare
  distinct, which would silently defeat dedup) — ``investor_code`` uses the
  ``'_AGG_'`` non-null sentinel for non-investor aggregates.

The ``DigestRefreshJob`` here is a *SQLite-persisted* job — deliberately NOT
the in-memory ``web.backend.job_manager.Job`` / ``AnalysisRequest`` used by the
analysis plane. A digest refresh is a singleton background sweep; its state
must survive process restarts and be pollable, so it lives in the DB.
"""

from __future__ import annotations

import datetime
import json
import os
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from tradingagents.storage.sqlite_base import open_sqlite

SCHEMA_VERSION = 3

# Closed value sets — kept in one place so callers and CHECK constraints agree.
TRANSCRIPT_STATUSES = (
    "pending",
    "ok",
    "no_captions",
    "blocked",
    "rate_limited",
    "transient_error",
    "permanent_error",
)
CROSS_REF_STATUSES = ("ok", "unavailable", "stale")
DATAROMA_KINDS = ("most_bought", "most_sold", "big_bets", "top_owned", "investor")
REFRESH_STATUSES = ("queued", "running", "done", "error")
_TERMINAL_REFRESH_STATUSES = ("done", "error")

# Sentinel investor_code for aggregate (non-investor) Dataroma snapshots, so the
# UNIQUE(kind, investor_code, as_of) key never contains a NULL.
AGG_INVESTOR_CODE = "_AGG_"


_SCHEMA_SQL = f"""
CREATE TABLE IF NOT EXISTS videos (
    video_id            TEXT PRIMARY KEY,
    channel_id          TEXT,
    channel_name        TEXT,
    lang                TEXT,
    title               TEXT,
    published_at        TEXT,
    url                 TEXT,
    transcript          TEXT,
    transcript_type     TEXT,
    transcript_status   TEXT CHECK(transcript_status IN {TRANSCRIPT_STATUSES}),
    attempt_count       INTEGER DEFAULT 0,
    next_retry_at       TEXT,
    last_error          TEXT,
    fetched_at          TEXT
);
CREATE INDEX IF NOT EXISTS idx_videos_published   ON videos(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_videos_channel     ON videos(channel_id);
CREATE INDEX IF NOT EXISTS idx_videos_retry       ON videos(transcript_status, next_retry_at);

CREATE TABLE IF NOT EXISTS video_reports (
    video_id            TEXT PRIMARY KEY REFERENCES videos(video_id) ON DELETE CASCADE,
    summary             TEXT,
    bullets_json        TEXT,
    overall_stance      TEXT,
    summary_model       TEXT,
    summary_provider    TEXT,
    summary_cost_usd    REAL,
    cost_estimated      BOOL,
    summarized_at       TEXT
);

CREATE TABLE IF NOT EXISTS report_tickers (
    id                  INTEGER PRIMARY KEY,
    video_id            TEXT NOT NULL REFERENCES videos(video_id) ON DELETE CASCADE,
    ticker              TEXT NOT NULL,
    ticker_unverified   BOOL,
    stance              TEXT,
    held                BOOL,
    matched_symbol      TEXT,
    cross_ref_status    TEXT CHECK(cross_ref_status IN {CROSS_REF_STATUSES}) DEFAULT 'ok',
    UNIQUE(video_id, ticker)
);
CREATE INDEX IF NOT EXISTS idx_report_tickers_video ON report_tickers(video_id);
CREATE INDEX IF NOT EXISTS idx_report_tickers_ticker ON report_tickers(ticker);

CREATE TABLE IF NOT EXISTS analyst_views (
    channel_id          TEXT PRIMARY KEY,
    rolling_summary     TEXT,
    window_n            INTEGER,
    updated_at          TEXT
);

CREATE TABLE IF NOT EXISTS dataroma_snapshots (
    id                  INTEGER PRIMARY KEY,
    kind                TEXT NOT NULL CHECK(kind IN {DATAROMA_KINDS}),
    investor_code       TEXT NOT NULL DEFAULT '{AGG_INVESTOR_CODE}',
    derived_summary     TEXT,
    source_url          TEXT,
    as_of               TEXT NOT NULL,
    last_checked_at     TEXT,
    UNIQUE(kind, investor_code, as_of)
);
CREATE INDEX IF NOT EXISTS idx_dataroma_kind ON dataroma_snapshots(kind, as_of DESC);

CREATE TABLE IF NOT EXISTS digest_refresh_jobs (
    job_id              TEXT PRIMARY KEY,
    pipeline            TEXT NOT NULL DEFAULT 'legacy',
    status              TEXT CHECK(status IN {REFRESH_STATUSES}),
    sources_json        TEXT,
    counts_json         TEXT,
    errors_json         TEXT,
    started_at          TEXT,
    ended_at            TEXT
);
CREATE INDEX IF NOT EXISTS idx_refresh_status ON digest_refresh_jobs(status);
CREATE UNIQUE INDEX IF NOT EXISTS idx_refresh_active_pipeline
    ON digest_refresh_jobs(pipeline)
    WHERE status IN ('queued', 'running');

CREATE TABLE IF NOT EXISTS dataroma_managers (
    manager_code        TEXT PRIMARY KEY,
    display_name        TEXT NOT NULL,
    sec_cik             TEXT,
    enabled             BOOL NOT NULL DEFAULT 1,
    priority            INTEGER NOT NULL DEFAULT 50,
    source_url          TEXT,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dataroma_managers_enabled
    ON dataroma_managers(enabled, priority DESC, display_name);

CREATE TABLE IF NOT EXISTS dataroma_activity (
    guid                TEXT PRIMARY KEY,
    manager_code        TEXT NOT NULL,
    manager_name        TEXT NOT NULL,
    filing_quarter      TEXT,
    published_at        TEXT,
    source_url          TEXT,
    actions_json        TEXT NOT NULL,
    fetched_at          TEXT NOT NULL,
    FOREIGN KEY(manager_code) REFERENCES dataroma_managers(manager_code)
);
CREATE INDEX IF NOT EXISTS idx_dataroma_activity_published
    ON dataroma_activity(published_at DESC, manager_code);

CREATE TABLE IF NOT EXISTS sec13f_holdings (
    manager_code        TEXT NOT NULL,
    filing_quarter      TEXT NOT NULL,
    cusip               TEXT NOT NULL,
    ticker              TEXT,
    company_name        TEXT NOT NULL,
    shares              REAL,
    value_usd           REAL,
    weight_pct          REAL,
    filed_at            TEXT,
    source_url          TEXT,
    fetched_at          TEXT NOT NULL,
    PRIMARY KEY(manager_code, filing_quarter, cusip),
    FOREIGN KEY(manager_code) REFERENCES dataroma_managers(manager_code)
);
CREATE INDEX IF NOT EXISTS idx_sec13f_holdings_ticker
    ON sec13f_holdings(ticker, filing_quarter DESC);
"""

_STARTER_MANAGERS = (
    ("BRK", "Berkshire Hathaway", 100),
    ("SAM", "SAM", 80),
    ("PI", "PI", 70),
    ("FS", "FS", 60),
)


class RefreshInProgressError(RuntimeError):
    """Raised when a digest refresh is requested while another is queued/running.

    A digest refresh is a singleton sweep; a second concurrent request is
    rejected rather than racing the first.
    """


def _default_db_path() -> Path:
    override = os.environ.get("TRADINGAGENTS_NEWS_DB_PATH")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".tradingagents" / "db" / "news.db"


def _now_iso() -> str:
    """UTC timestamp as an ISO-8601 string (human-greppable, lexically sortable)."""
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


@contextmanager
def open_db(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Open a connection with sane pragmas; init schema on first use."""
    with open_sqlite(path, _default_db_path, _init_schema) as conn:
        yield conn


def _init_schema(conn: sqlite3.Connection) -> None:
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    if current >= SCHEMA_VERSION:
        return
    if current == 0:
        conn.executescript(_SCHEMA_SQL)
    else:
        if current < 2:
            _migrate_v2(conn)
        if current < 3:
            _migrate_v3(conn)
    _seed_starter_managers(conn)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _migrate_v2(conn: sqlite3.Connection) -> None:
    columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(digest_refresh_jobs)").fetchall()
    }
    if "pipeline" not in columns:
        conn.execute(
            "ALTER TABLE digest_refresh_jobs "
            "ADD COLUMN pipeline TEXT NOT NULL DEFAULT 'legacy'"
        )
    conn.executescript(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_refresh_active_pipeline
            ON digest_refresh_jobs(pipeline)
            WHERE status IN ('queued', 'running');

        CREATE TABLE IF NOT EXISTS dataroma_managers (
            manager_code        TEXT PRIMARY KEY,
            display_name        TEXT NOT NULL,
            sec_cik             TEXT,
            enabled             BOOL NOT NULL DEFAULT 1,
            priority            INTEGER NOT NULL DEFAULT 50,
            source_url          TEXT,
            created_at          TEXT NOT NULL,
            updated_at          TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_dataroma_managers_enabled
            ON dataroma_managers(enabled, priority DESC, display_name);

        CREATE TABLE IF NOT EXISTS dataroma_activity (
            guid                TEXT PRIMARY KEY,
            manager_code        TEXT NOT NULL,
            manager_name        TEXT NOT NULL,
            filing_quarter      TEXT,
            published_at        TEXT,
            source_url          TEXT,
            actions_json        TEXT NOT NULL,
            fetched_at          TEXT NOT NULL,
            FOREIGN KEY(manager_code) REFERENCES dataroma_managers(manager_code)
        );
        CREATE INDEX IF NOT EXISTS idx_dataroma_activity_published
            ON dataroma_activity(published_at DESC, manager_code);
        """
    )


def _migrate_v3(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS sec13f_holdings (
            manager_code        TEXT NOT NULL,
            filing_quarter      TEXT NOT NULL,
            cusip               TEXT NOT NULL,
            ticker              TEXT,
            company_name        TEXT NOT NULL,
            shares              REAL,
            value_usd           REAL,
            weight_pct          REAL,
            filed_at            TEXT,
            source_url          TEXT,
            fetched_at          TEXT NOT NULL,
            PRIMARY KEY(manager_code, filing_quarter, cusip),
            FOREIGN KEY(manager_code) REFERENCES dataroma_managers(manager_code)
        );
        CREATE INDEX IF NOT EXISTS idx_sec13f_holdings_ticker
            ON sec13f_holdings(ticker, filing_quarter DESC);
        """
    )


def _seed_starter_managers(conn: sqlite3.Connection) -> None:
    now = _now_iso()
    conn.executemany(
        """
        INSERT OR IGNORE INTO dataroma_managers (
            manager_code, display_name, enabled, priority, source_url,
            created_at, updated_at
        ) VALUES (?, ?, 1, ?, ?, ?, ?)
        """,
        [
            (
                code,
                name,
                priority,
                f"https://www.dataroma.com/m/holdings.php?m={code}",
                now,
                now,
            )
            for code, name, priority in _STARTER_MANAGERS
        ],
    )


def _as_bool_int(value: bool | None) -> int | None:
    """Store Python bools as 0/1 ints; pass None through untouched."""
    return None if value is None else int(bool(value))


# ---------- videos ----------


def insert_discovered_video(
    conn: sqlite3.Connection,
    *,
    video_id: str,
    channel_id: str | None = None,
    channel_name: str | None = None,
    lang: str | None = None,
    title: str | None = None,
    published_at: str | None = None,
    url: str | None = None,
) -> bool:
    """Insert feed metadata without overwriting transcript state."""
    cur = conn.execute(
        """
        INSERT OR IGNORE INTO videos (
            video_id, channel_id, channel_name, lang, title, published_at, url,
            transcript_status, attempt_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', 0)
        """,
        (video_id, channel_id, channel_name, lang, title, published_at, url),
    )
    return cur.rowcount == 1


def update_transcript_state(
    conn: sqlite3.Connection,
    *,
    video_id: str,
    transcript_status: str,
    attempt_count: int,
    next_retry_at: str | None,
    last_error: str | None,
    fetched_at: str | None,
    transcript: str | None = None,
    transcript_type: str | None = None,
    preserve_transcript: bool = True,
) -> None:
    """Update only transcript-owned columns for an existing video."""
    transcript_sql = (
        "transcript = COALESCE(?, transcript), transcript_type = COALESCE(?, transcript_type),"
        if preserve_transcript
        else "transcript = ?, transcript_type = ?,"
    )
    cur = conn.execute(
        f"""
        UPDATE videos SET
            {transcript_sql}
            transcript_status = ?, attempt_count = ?, next_retry_at = ?,
            last_error = ?, fetched_at = ?
        WHERE video_id = ?
        """,
        (
            transcript,
            transcript_type,
            transcript_status,
            attempt_count,
            next_retry_at,
            last_error,
            fetched_at,
            video_id,
        ),
    )
    if cur.rowcount != 1:
        raise LookupError(f"cannot update transcript for unknown video: {video_id}")


def upsert_video(
    conn: sqlite3.Connection,
    *,
    video_id: str,
    channel_id: str | None = None,
    channel_name: str | None = None,
    lang: str | None = None,
    title: str | None = None,
    published_at: str | None = None,
    url: str | None = None,
    transcript: str | None = None,
    transcript_type: str | None = None,
    transcript_status: str = "pending",
    attempt_count: int = 0,
    next_retry_at: str | None = None,
    last_error: str | None = None,
    fetched_at: str | None = None,
) -> None:
    """Insert or fully replace a video row (idempotent on ``video_id`` PK)."""
    conn.execute(
        """
        INSERT INTO videos (
            video_id, channel_id, channel_name, lang, title, published_at, url,
            transcript, transcript_type, transcript_status, attempt_count,
            next_retry_at, last_error, fetched_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(video_id) DO UPDATE SET
            channel_id = excluded.channel_id,
            channel_name = excluded.channel_name,
            lang = excluded.lang,
            title = excluded.title,
            published_at = excluded.published_at,
            url = excluded.url,
            transcript = excluded.transcript,
            transcript_type = excluded.transcript_type,
            transcript_status = excluded.transcript_status,
            attempt_count = excluded.attempt_count,
            next_retry_at = excluded.next_retry_at,
            last_error = excluded.last_error,
            fetched_at = excluded.fetched_at
        """,
        (
            video_id, channel_id, channel_name, lang, title, published_at, url,
            transcript, transcript_type, transcript_status, attempt_count,
            next_retry_at, last_error, fetched_at,
        ),
    )


def get_video(conn: sqlite3.Connection, video_id: str) -> dict | None:
    """Return the video row for ``video_id``, or ``None`` if not ingested."""
    row = conn.execute("SELECT * FROM videos WHERE video_id = ?", (video_id,)).fetchone()
    return dict(row) if row else None


def list_videos(
    conn: sqlite3.Connection,
    *,
    channel_id: str | None = None,
    transcript_status: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict]:
    """Return videos newest-first, optionally filtered by channel and transcript status, paged."""
    where: list[str] = []
    params: list[Any] = []
    if channel_id:
        where.append("channel_id = ?")
        params.append(channel_id)
    if transcript_status:
        where.append("transcript_status = ?")
        params.append(transcript_status)
    sql = "SELECT * FROM videos"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY published_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


# ---------- video_reports ----------


def upsert_video_report(
    conn: sqlite3.Connection,
    *,
    video_id: str,
    summary: str | None = None,
    bullets: list | None = None,
    overall_stance: str | None = None,
    summary_model: str | None = None,
    summary_provider: str | None = None,
    summary_cost_usd: float | None = None,
    cost_estimated: bool | None = None,
    summarized_at: str | None = None,
) -> None:
    """Insert or replace the LLM summary for a video (idempotent on ``video_id``).

    ``bullets`` is JSON-encoded into ``bullets_json``.
    """
    conn.execute(
        """
        INSERT INTO video_reports (
            video_id, summary, bullets_json, overall_stance, summary_model,
            summary_provider, summary_cost_usd, cost_estimated, summarized_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(video_id) DO UPDATE SET
            summary = excluded.summary,
            bullets_json = excluded.bullets_json,
            overall_stance = excluded.overall_stance,
            summary_model = excluded.summary_model,
            summary_provider = excluded.summary_provider,
            summary_cost_usd = excluded.summary_cost_usd,
            cost_estimated = excluded.cost_estimated,
            summarized_at = excluded.summarized_at
        """,
        (
            video_id, summary,
            json.dumps(bullets) if bullets is not None else None,
            overall_stance, summary_model, summary_provider, summary_cost_usd,
            _as_bool_int(cost_estimated), summarized_at,
        ),
    )


def get_video_report(conn: sqlite3.Connection, video_id: str) -> dict | None:
    """Return the LLM summary row for ``video_id``, or ``None`` if not summarised."""
    row = conn.execute(
        "SELECT * FROM video_reports WHERE video_id = ?", (video_id,)
    ).fetchone()
    return dict(row) if row else None


# ---------- report_tickers (one row per (video, ticker) — opposite stances OK) ----------


def upsert_report_ticker(
    conn: sqlite3.Connection,
    *,
    video_id: str,
    ticker: str,
    ticker_unverified: bool | None = None,
    stance: str | None = None,
    held: bool | None = None,
    matched_symbol: str | None = None,
    cross_ref_status: str = "ok",
) -> None:
    """Insert or update one per-ticker stance row for a video.

    Distinct tickers on the same video are separate rows, so one video can hold
    two tickers with opposite stances. Idempotent on the ``(video_id, ticker)``
    UNIQUE key.
    """
    conn.execute(
        """
        INSERT INTO report_tickers (
            video_id, ticker, ticker_unverified, stance, held,
            matched_symbol, cross_ref_status
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(video_id, ticker) DO UPDATE SET
            ticker_unverified = excluded.ticker_unverified,
            stance = excluded.stance,
            held = excluded.held,
            matched_symbol = excluded.matched_symbol,
            cross_ref_status = excluded.cross_ref_status
        """,
        (
            video_id, ticker, _as_bool_int(ticker_unverified), stance,
            _as_bool_int(held), matched_symbol, cross_ref_status,
        ),
    )


def list_report_tickers(conn: sqlite3.Connection, video_id: str) -> list[dict]:
    """Return every per-ticker stance row for ``video_id``, ordered by ticker."""
    rows = conn.execute(
        "SELECT * FROM report_tickers WHERE video_id = ? ORDER BY ticker",
        (video_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def list_digest_video_rows(
    conn: sqlite3.Connection,
    *,
    where_sql: str = "",
    params: list[Any] | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[dict]]:
    """Return a joined digest read model in two statements regardless of page size."""
    params = list(params or [])
    total = conn.execute(
        f"SELECT COUNT(*) FROM videos v{where_sql}", params
    ).fetchone()[0]
    rows = conn.execute(
        f"""
        WITH page AS (
            SELECT v.* FROM videos v{where_sql}
            ORDER BY v.published_at DESC LIMIT ? OFFSET ?
        )
        SELECT
            p.*,
            vr.summary AS report_summary,
            vr.bullets_json AS report_bullets_json,
            vr.overall_stance AS report_overall_stance,
            vr.summary_model AS report_summary_model,
            vr.summary_provider AS report_summary_provider,
            vr.summary_cost_usd AS report_summary_cost_usd,
            vr.cost_estimated AS report_cost_estimated,
            vr.summarized_at AS report_summarized_at,
            rt.ticker AS ticker,
            rt.ticker_unverified AS ticker_unverified,
            rt.stance AS ticker_stance,
            rt.held AS ticker_held,
            rt.matched_symbol AS ticker_matched_symbol,
            rt.cross_ref_status AS ticker_cross_ref_status
        FROM page p
        LEFT JOIN video_reports vr ON vr.video_id = p.video_id
        LEFT JOIN report_tickers rt ON rt.video_id = p.video_id
        ORDER BY p.published_at DESC, rt.ticker
        """,
        [*params, limit, offset],
    ).fetchall()
    return total, [dict(row) for row in rows]


# ---------- analyst_views (rolling per-channel summary) ----------


def upsert_analyst_view(
    conn: sqlite3.Connection,
    *,
    channel_id: str,
    rolling_summary: str | None = None,
    window_n: int | None = None,
    updated_at: str | None = None,
) -> None:
    """Insert or replace the rolling summary for a channel (idempotent on PK)."""
    conn.execute(
        """
        INSERT INTO analyst_views (channel_id, rolling_summary, window_n, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(channel_id) DO UPDATE SET
            rolling_summary = excluded.rolling_summary,
            window_n = excluded.window_n,
            updated_at = excluded.updated_at
        """,
        (channel_id, rolling_summary, window_n, updated_at or _now_iso()),
    )


def get_analyst_view(conn: sqlite3.Connection, channel_id: str) -> dict | None:
    """Return the rolling per-channel analyst summary for ``channel_id``, or ``None``."""
    row = conn.execute(
        "SELECT * FROM analyst_views WHERE channel_id = ?", (channel_id,)
    ).fetchone()
    return dict(row) if row else None


# ---------- dataroma_snapshots (derived text only, deduped on natural key) ----------


def upsert_dataroma_snapshot(
    conn: sqlite3.Connection,
    *,
    kind: str,
    as_of: str,
    investor_code: str = AGG_INVESTOR_CODE,
    derived_summary: str | None = None,
    source_url: str | None = None,
    last_checked_at: str | None = None,
) -> None:
    """Upsert a derived Dataroma snapshot, deduped on ``(kind, investor_code, as_of)``.

    Re-inserting the same natural key is a no-op for row count (never duplicates
    or raises); the mutable ``derived_summary`` / ``source_url`` / re-check
    timestamp are refreshed in place. ``investor_code`` defaults to the
    ``'_AGG_'`` sentinel for non-investor aggregates so the UNIQUE key never
    holds a NULL. Stores derived text only — no raw Dataroma columns.
    """
    conn.execute(
        """
        INSERT INTO dataroma_snapshots (
            kind, investor_code, derived_summary, source_url, as_of, last_checked_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(kind, investor_code, as_of) DO UPDATE SET
            derived_summary = excluded.derived_summary,
            source_url = excluded.source_url,
            last_checked_at = excluded.last_checked_at
        """,
        (
            kind, investor_code, derived_summary, source_url, as_of,
            last_checked_at or _now_iso(),
        ),
    )


def list_dataroma_snapshots(
    conn: sqlite3.Connection,
    *,
    kind: str | None = None,
    investor_code: str | None = None,
) -> list[dict]:
    """Return Dataroma snapshots newest-first, optionally filtered by kind and investor code."""
    where: list[str] = []
    params: list[Any] = []
    if kind:
        where.append("kind = ?")
        params.append(kind)
    if investor_code:
        where.append("investor_code = ?")
        params.append(investor_code)
    sql = "SELECT * FROM dataroma_snapshots"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY as_of DESC, kind"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


# ---------- dataroma_managers / dataroma_activity ----------


def upsert_dataroma_manager(
    conn: sqlite3.Connection,
    *,
    manager_code: str,
    display_name: str,
    sec_cik: str | None = None,
    enabled: bool = True,
    priority: int = 50,
    source_url: str | None = None,
) -> None:
    now = _now_iso()
    conn.execute(
        """
        INSERT INTO dataroma_managers (
            manager_code, display_name, sec_cik, enabled, priority, source_url,
            created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(manager_code) DO UPDATE SET
            display_name = excluded.display_name,
            sec_cik = COALESCE(excluded.sec_cik, dataroma_managers.sec_cik),
            enabled = excluded.enabled,
            priority = excluded.priority,
            source_url = COALESCE(excluded.source_url, dataroma_managers.source_url),
            updated_at = excluded.updated_at
        """,
        (
            manager_code,
            display_name,
            sec_cik,
            _as_bool_int(enabled),
            priority,
            source_url,
            now,
            now,
        ),
    )


def list_dataroma_managers(
    conn: sqlite3.Connection,
    *,
    enabled_only: bool = False,
) -> list[dict]:
    sql = "SELECT * FROM dataroma_managers"
    if enabled_only:
        sql += " WHERE enabled = 1"
    sql += " ORDER BY priority DESC, display_name, manager_code"
    return [dict(row) for row in conn.execute(sql).fetchall()]


def upsert_dataroma_activity(
    conn: sqlite3.Connection,
    *,
    guid: str,
    manager_code: str,
    manager_name: str,
    filing_quarter: str | None,
    published_at: str | None,
    source_url: str | None,
    actions: dict[str, list[str]],
    fetched_at: str | None = None,
) -> bool:
    now = _now_iso()
    conn.execute(
        """
        INSERT INTO dataroma_managers (
            manager_code, display_name, enabled, priority, source_url,
            created_at, updated_at
        ) VALUES (?, ?, 1, 50, ?, ?, ?)
        ON CONFLICT(manager_code) DO UPDATE SET
            display_name = excluded.display_name,
            source_url = COALESCE(excluded.source_url, dataroma_managers.source_url),
            updated_at = excluded.updated_at
        """,
        (
            manager_code,
            manager_name,
            f"https://www.dataroma.com/m/holdings.php?m={manager_code}",
            now,
            now,
        ),
    )
    existed = conn.execute(
        "SELECT 1 FROM dataroma_activity WHERE guid = ?",
        (guid,),
    ).fetchone() is not None
    cur = conn.execute(
        """
        INSERT INTO dataroma_activity (
            guid, manager_code, manager_name, filing_quarter, published_at,
            source_url, actions_json, fetched_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(guid) DO UPDATE SET
            manager_code = excluded.manager_code,
            manager_name = excluded.manager_name,
            filing_quarter = excluded.filing_quarter,
            published_at = excluded.published_at,
            source_url = excluded.source_url,
            actions_json = excluded.actions_json,
            fetched_at = excluded.fetched_at
        """,
        (
            guid,
            manager_code,
            manager_name,
            filing_quarter,
            published_at,
            source_url,
            json.dumps(actions, sort_keys=True),
            fetched_at or _now_iso(),
        ),
    )
    return cur.rowcount == 1 and not existed


def list_dataroma_activity(
    conn: sqlite3.Connection,
    *,
    manager_code: str | None = None,
    limit: int = 200,
) -> list[dict]:
    sql = "SELECT * FROM dataroma_activity"
    params: list[Any] = []
    if manager_code:
        sql += " WHERE manager_code = ?"
        params.append(manager_code)
    sql += " ORDER BY COALESCE(published_at, fetched_at) DESC, guid LIMIT ?"
    params.append(limit)
    rows = [dict(row) for row in conn.execute(sql, params).fetchall()]
    for row in rows:
        try:
            row["actions"] = json.loads(row.pop("actions_json"))
        except (json.JSONDecodeError, TypeError):
            row["actions"] = {}
    return rows


# ---------- sec13f_holdings ----------


def replace_sec13f_holdings(
    conn: sqlite3.Connection,
    *,
    manager_code: str,
    filing_quarter: str,
    holdings: list[dict[str, Any]],
    filed_at: str | None = None,
    source_url: str | None = None,
    fetched_at: str | None = None,
) -> int:
    stamp = fetched_at or _now_iso()
    conn.execute(
        "DELETE FROM sec13f_holdings WHERE manager_code = ? AND filing_quarter = ?",
        (manager_code, filing_quarter),
    )
    rows = [
        (
            manager_code,
            filing_quarter,
            str(holding["cusip"]),
            holding.get("ticker"),
            holding.get("company_name") or holding.get("ticker") or str(holding["cusip"]),
            holding.get("shares"),
            holding.get("value_usd"),
            holding.get("weight_pct"),
            filed_at,
            source_url,
            stamp,
        )
        for holding in holdings
        if holding.get("cusip")
    ]
    conn.executemany(
        """
        INSERT INTO sec13f_holdings (
            manager_code, filing_quarter, cusip, ticker, company_name, shares,
            value_usd, weight_pct, filed_at, source_url, fetched_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    return len(rows)


def list_sec13f_holdings(
    conn: sqlite3.Connection,
    *,
    manager_code: str | None = None,
    filing_quarter: str | None = None,
) -> list[dict]:
    where: list[str] = []
    params: list[Any] = []
    if manager_code:
        where.append("manager_code = ?")
        params.append(manager_code)
    if filing_quarter:
        where.append("filing_quarter = ?")
        params.append(filing_quarter)
    sql = "SELECT * FROM sec13f_holdings"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += (
        " ORDER BY filing_quarter DESC, "
        "CASE WHEN weight_pct IS NULL THEN 1 ELSE 0 END, weight_pct DESC, company_name"
    )
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


# ---------- DigestRefreshJob (SQLite-persisted refresh state machine) ----------


def create_refresh_job(
    conn: sqlite3.Connection,
    sources: list[str],
    *,
    pipeline: str = "legacy",
) -> str:
    """Create a ``queued`` refresh job and return its ``job_id``.

    Enforces one active job per pipeline: if a job for ``pipeline`` is already
    ``queued`` or ``running``, a second concurrent refresh is rejected with
    :class:`RefreshInProgressError`. The check-and-insert runs inside a
    ``BEGIN IMMEDIATE`` transaction so it is atomic against other writers.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        existing = conn.execute(
            "SELECT job_id, status FROM digest_refresh_jobs "
            "WHERE pipeline = ? AND status IN ('queued', 'running') "
            "ORDER BY started_at LIMIT 1",
            (pipeline,),
        ).fetchone()
        if existing is not None:
            raise RefreshInProgressError(
                f"refresh job {existing['job_id']} is already {existing['status']}"
            )
        job_id = str(uuid.uuid4())
        conn.execute(
            """
            INSERT INTO digest_refresh_jobs (
                job_id, pipeline, status, sources_json, counts_json, errors_json,
                started_at, ended_at
            ) VALUES (?, ?, 'queued', ?, NULL, NULL, NULL, NULL)
            """,
            (job_id, pipeline, json.dumps(sources)),
        )
        conn.execute("COMMIT")
        return job_id
    except Exception:
        conn.execute("ROLLBACK")
        raise


def claim_refresh_job(conn: sqlite3.Connection, job_id: str) -> bool:
    """Atomically claim a queued job for execution (``queued`` -> ``running``).

    Returns ``True`` iff this call flipped the job to ``running``. A second
    claim of the same job (or of an unknown/non-queued job) returns ``False`` —
    it lost the race. ``started_at`` is stamped on the winning claim.
    """
    cur = conn.execute(
        "UPDATE digest_refresh_jobs SET status = 'running', started_at = ? "
        "WHERE job_id = ? AND status = 'queued'",
        (_now_iso(), job_id),
    )
    return cur.rowcount == 1


def get_refresh_job(conn: sqlite3.Connection, job_id: str) -> dict | None:
    """Poll a refresh job by id; return its row as a dict, or ``None``."""
    row = conn.execute(
        "SELECT * FROM digest_refresh_jobs WHERE job_id = ?", (job_id,)
    ).fetchone()
    return dict(row) if row else None


def update_refresh_job(
    conn: sqlite3.Connection,
    job_id: str,
    *,
    status: str | None = None,
    counts: dict | None = None,
    errors: dict | None = None,
    ended_at: str | None = None,
) -> None:
    """Partial update of a refresh job's status / counts / errors / ended_at.

    Only the provided fields are written. ``counts`` and ``errors`` are
    JSON-encoded. When ``status`` transitions to a terminal state
    (``done``/``error``) and ``ended_at`` is not given, ``ended_at`` is
    auto-stamped with the current time.
    """
    parts: list[str] = []
    params: list[Any] = []
    if status is not None:
        if status not in REFRESH_STATUSES:
            raise ValueError(f"invalid refresh status: {status!r}")
        parts.append("status = ?")
        params.append(status)
    if counts is not None:
        parts.append("counts_json = ?")
        params.append(json.dumps(counts))
    if errors is not None:
        parts.append("errors_json = ?")
        params.append(json.dumps(errors))
    if ended_at is not None:
        parts.append("ended_at = ?")
        params.append(ended_at)
    elif status in _TERMINAL_REFRESH_STATUSES:
        parts.append("ended_at = ?")
        params.append(_now_iso())
    if not parts:
        return
    params.append(job_id)
    conn.execute(
        f"UPDATE digest_refresh_jobs SET {', '.join(parts)} WHERE job_id = ?",
        params,
    )


def cancel_refresh_job(conn: sqlite3.Connection, job_id: str) -> bool:
    """Cancel a still-``queued`` refresh job (no-op cancel semantics).

    Semantics: only a job still in ``queued`` can be cancelled — it transitions
    to ``error`` with an ``errors_json`` note and a stamped ``ended_at``. A job
    that is already ``running``, ``done``, or ``error``, or that does not exist,
    is left untouched and ``False`` is returned. This is no-op-safe: calling
    twice flips ``queued`` -> ``error`` on the first call, and the second call
    finds it no longer ``queued`` and returns ``False``. (A running job is not
    interrupted here — cooperative cancellation of an in-flight sweep is a
    downstream concern.)

    Returns ``True`` iff this call actually cancelled a queued job.
    """
    cur = conn.execute(
        "UPDATE digest_refresh_jobs "
        "SET status = 'error', errors_json = ?, ended_at = ? "
        "WHERE job_id = ? AND status = 'queued'",
        (json.dumps({"cancelled": "cancelled before start"}), _now_iso(), job_id),
    )
    return cur.rowcount == 1
