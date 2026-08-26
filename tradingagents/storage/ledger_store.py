"""Append-only IBKR ledger backed by SQLite.

Mirrors the design of :mod:`tradingagents.storage.analysis_store`:
- pure stdlib ``sqlite3``, WAL mode, FK on
- schema versioned via ``PRAGMA user_version``
- connection-per-call context manager
- ``INSERT OR IGNORE`` for idempotency on the append-only tables

The ledger is broker-of-truth. ``ledger_trades``, ``ledger_corporate_actions``,
``ledger_cash_flows``, ``flex_pulls`` are append-only (corrections happen via
new compensating rows, not UPDATEs). ``positions_snapshot``, ``fx_rates_daily``
are materialized — truncated and rebuilt by ``positions.py`` and the Flex pull
respectively.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

from tradingagents.dataflows.ibkr.models import (
    CashFlow,
    CashFlowType,
    CashReportEntry,
    CorporateAction,
    CorporateActionType,
    EquitySummary,
    FlexPullResult,
    FxRate,
    Position,
    TradeRow,
)
from tradingagents.storage.sqlite_base import open_sqlite

logger = logging.getLogger(__name__)


def make_instrument_key(isin: str | None, symbol: str) -> str:
    """Stable key for subcategory mapping: ISIN when present, else 'SYM:<symbol>'.

    Handles cash/forex positions (EUR.USD, etc.) that have no ISIN.
    """
    if isin and isin.strip():
        return isin.strip()
    return f"SYM:{symbol}"


SCHEMA_VERSION = 6

# Watchlist column bounds — kept in Python so the API layer and the DB CHECK
# constraints agree on the same values (mirrors news_store's closed-value-set
# convention). Keep in sync with the CHECK clauses in the ``watchlist`` DDL below.
MAX_THESIS_NOTE_LEN = 2000
WATCHLIST_TRIGGER_DIRECTIONS = ("above", "below")

# Sentinel distinguishing "field omitted" from "field explicitly set to NULL" in
# partial updates, so a nullable column (trigger_price, trigger_direction,
# archived_at) can be *cleared* to NULL without conflating that with "leave as-is".
_UNSET: object = object()


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ledger_trades (
    trade_id            TEXT PRIMARY KEY,
    ib_exec_id          TEXT NOT NULL,
    ib_order_id         TEXT,
    account_id          TEXT NOT NULL,
    con_id              INTEGER NOT NULL,
    symbol              TEXT NOT NULL,
    isin                TEXT,
    asset_class         TEXT NOT NULL,
    listing_exchange    TEXT,
    executing_exchange  TEXT,
    currency            TEXT NOT NULL,
    quantity_signed     REAL NOT NULL,
    trade_price         REAL NOT NULL,
    proceeds            REAL NOT NULL,
    ib_commission       REAL NOT NULL,
    taxes               REAL NOT NULL DEFAULT 0,
    other_fees          REAL NOT NULL DEFAULT 0,
    fx_rate_to_base     REAL NOT NULL,
    base_currency       TEXT NOT NULL,
    trade_dt            TEXT NOT NULL,
    settle_dt           TEXT,
    order_dt            TEXT,
    open_close          TEXT,
    lot_id              TEXT,
    buy_sell            TEXT NOT NULL,
    notes               TEXT,
    source              TEXT NOT NULL,
    source_run_id       TEXT NOT NULL,
    ingested_at         REAL NOT NULL,
    UNIQUE(account_id, ib_exec_id)
);
CREATE INDEX IF NOT EXISTS idx_trades_account_dt ON ledger_trades(account_id, trade_dt);
CREATE INDEX IF NOT EXISTS idx_trades_conid      ON ledger_trades(account_id, con_id);
CREATE INDEX IF NOT EXISTS idx_trades_symbol     ON ledger_trades(account_id, symbol);

CREATE TABLE IF NOT EXISTS ledger_corporate_actions (
    action_id           TEXT PRIMARY KEY,
    account_id          TEXT NOT NULL,
    con_id              INTEGER NOT NULL,
    symbol              TEXT NOT NULL,
    isin                TEXT,
    action_type         TEXT NOT NULL,
    ex_date             TEXT NOT NULL,
    pay_date            TEXT,
    ratio               REAL,
    cash_per_share      REAL,
    currency            TEXT,
    quantity_delta      REAL,
    cash_delta          REAL,
    fx_rate_to_base     REAL,
    description         TEXT,
    source              TEXT NOT NULL,
    source_run_id       TEXT NOT NULL,
    ingested_at         REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ca_account_date ON ledger_corporate_actions(account_id, ex_date);
CREATE INDEX IF NOT EXISTS idx_ca_conid        ON ledger_corporate_actions(account_id, con_id);

CREATE TABLE IF NOT EXISTS ledger_cash_flows (
    flow_id             TEXT PRIMARY KEY,
    account_id          TEXT NOT NULL,
    currency            TEXT NOT NULL,
    amount              REAL NOT NULL,
    flow_type           TEXT NOT NULL,
    flow_dt             TEXT NOT NULL,
    description         TEXT,
    fx_rate_to_base     REAL,
    source              TEXT NOT NULL,
    source_run_id       TEXT NOT NULL,
    ingested_at         REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_flows_account_dt ON ledger_cash_flows(account_id, flow_dt);

CREATE TABLE IF NOT EXISTS flex_pulls (
    run_id              TEXT PRIMARY KEY,
    query_id            INTEGER NOT NULL,
    pulled_at           REAL NOT NULL,
    period_from         TEXT,
    period_to           TEXT,
    xml_path            TEXT NOT NULL,
    xml_sha256          TEXT NOT NULL,
    trade_count         INTEGER NOT NULL DEFAULT 0,
    ca_count            INTEGER NOT NULL DEFAULT 0,
    flow_count          INTEGER NOT NULL DEFAULT 0,
    position_count      INTEGER NOT NULL DEFAULT 0,
    fx_rate_count       INTEGER NOT NULL DEFAULT 0,
    instrument_count    INTEGER NOT NULL DEFAULT 0,
    status              TEXT NOT NULL,
    error_message       TEXT
);

CREATE TABLE IF NOT EXISTS positions_snapshot (
    as_of_date              TEXT NOT NULL,
    account_id              TEXT NOT NULL,
    con_id                  INTEGER NOT NULL,
    symbol                  TEXT NOT NULL,
    isin                    TEXT,
    asset_class             TEXT NOT NULL,
    listing_exchange        TEXT,
    currency                TEXT NOT NULL,
    quantity                REAL NOT NULL,
    avg_cost_native         REAL NOT NULL,
    avg_cost_base           REAL NOT NULL,
    total_cost_basis_base   REAL NOT NULL,
    realized_pnl_ytd_base   REAL NOT NULL DEFAULT 0,
    lots_json               TEXT NOT NULL,
    PRIMARY KEY (as_of_date, account_id, con_id)
);
CREATE INDEX IF NOT EXISTS idx_snap_symbol ON positions_snapshot(account_id, symbol);

-- IBKR's authoritative point-in-time OpenPositions summary. Values are stored
-- in the instrument's native currency alongside fx_rate_to_base so consumers
-- can produce base-currency market value and unrealized P&L without depending
-- on a second market-data lookup.
CREATE TABLE IF NOT EXISTS broker_positions_snapshot (
    report_date          TEXT NOT NULL,
    account_id           TEXT NOT NULL,
    con_id               INTEGER NOT NULL,
    symbol               TEXT NOT NULL,
    asset_class          TEXT NOT NULL,
    currency             TEXT NOT NULL,
    quantity             REAL NOT NULL,
    cost_price           REAL,
    cost_basis_native    REAL,
    close_price          REAL,
    market_value_native  REAL,
    unrealized_pnl_native REAL,
    fx_rate_to_base      REAL,
    source_run_id        TEXT NOT NULL,
    ingested_at          REAL NOT NULL,
    PRIMARY KEY (report_date, account_id, con_id)
);
CREATE INDEX IF NOT EXISTS idx_broker_positions_account
    ON broker_positions_snapshot(account_id, report_date);

-- IBKR's authoritative base-currency account NAV. Unlike cash + current
-- positions, this includes report-date accruals and therefore matches the
-- account statement's total exactly.
CREATE TABLE IF NOT EXISTS broker_equity_summary (
    report_date          TEXT NOT NULL,
    account_id           TEXT NOT NULL,
    currency             TEXT NOT NULL,
    cash                 REAL NOT NULL,
    stock                REAL NOT NULL,
    funds                REAL NOT NULL,
    dividend_accruals    REAL NOT NULL,
    interest_accruals    REAL NOT NULL,
    total                REAL NOT NULL,
    source_run_id        TEXT NOT NULL,
    ingested_at          REAL NOT NULL,
    PRIMARY KEY (report_date, account_id)
);
CREATE INDEX IF NOT EXISTS idx_broker_equity_account
    ON broker_equity_summary(account_id, report_date);

-- IBKR's OWN authoritative point-in-time cash balance from the Activity Flex
-- <CashReport> section. One row per currency per pull; the currency='BASE_SUMMARY'
-- row carries the base-currency account total, the levelOfDetail='Currency' rows
-- carry native per-currency balances. Keyed so a re-pull for the same date
-- UPSERTs (overwrites) rather than duplicating. This SUPERSEDES the flawed
-- ledger_cash_flows reconstruction as the source of truth for cash.
CREATE TABLE IF NOT EXISTS cash_report_snapshot (
    as_of_date      TEXT NOT NULL,
    account_id      TEXT NOT NULL,
    currency        TEXT NOT NULL,
    level_of_detail TEXT,
    ending_cash     REAL NOT NULL,
    source_run_id   TEXT NOT NULL,
    ingested_at     REAL NOT NULL,
    PRIMARY KEY (as_of_date, account_id, currency)
);
CREATE INDEX IF NOT EXISTS idx_cash_report_account ON cash_report_snapshot(account_id, as_of_date);

CREATE TABLE IF NOT EXISTS fx_rates_daily (
    date            TEXT NOT NULL,
    currency        TEXT NOT NULL,
    base_currency   TEXT NOT NULL,
    rate            REAL NOT NULL,
    PRIMARY KEY (date, currency, base_currency)
);

CREATE TABLE IF NOT EXISTS instruments (
    con_id              INTEGER PRIMARY KEY,
    symbol              TEXT NOT NULL,
    asset_class         TEXT NOT NULL,
    description         TEXT,
    isin                TEXT,
    listing_exchange    TEXT,
    multiplier          REAL,
    last_seen_at        REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_instruments_symbol ON instruments(symbol);

CREATE TABLE IF NOT EXISTS reconciliation_log (
    reconciled_at   REAL NOT NULL,
    as_of_date      TEXT NOT NULL,
    account_id      TEXT NOT NULL,
    con_id          INTEGER NOT NULL,
    symbol          TEXT NOT NULL,
    ledger_qty      REAL NOT NULL,
    ibkr_qty        REAL NOT NULL,
    delta           REAL NOT NULL,
    severity        TEXT NOT NULL,
    resolved        INTEGER NOT NULL DEFAULT 0,
    notes           TEXT
);
CREATE INDEX IF NOT EXISTS idx_recon_asof ON reconciliation_log(as_of_date, account_id);

CREATE TABLE IF NOT EXISTS portfolio_subcategory (
    id          INTEGER PRIMARY KEY,
    label       TEXT    NOT NULL UNIQUE,
    color_hex   TEXT    NOT NULL,
    sort_order  INTEGER NOT NULL,
    is_seed     INTEGER NOT NULL DEFAULT 0,
    deletable   INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS instrument_subcategory (
    instrument_key  TEXT    PRIMARY KEY,
    subcategory_id  INTEGER NOT NULL REFERENCES portfolio_subcategory(id) ON DELETE CASCADE,
    source          TEXT    NOT NULL DEFAULT 'auto' CHECK(source IN ('auto','user')),
    updated_at      REAL    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_instrument_subcategory_subcat ON instrument_subcategory(subcategory_id);

CREATE TABLE IF NOT EXISTS watchlist (
    watchlist_id       INTEGER PRIMARY KEY,
    instrument_key     TEXT    NOT NULL,
    symbol             TEXT    NOT NULL,
    isin               TEXT,
    subcategory_id     INTEGER NOT NULL REFERENCES portfolio_subcategory(id) ON DELETE CASCADE,
    thesis_note        TEXT    NOT NULL DEFAULT '' CHECK(length(thesis_note) <= 2000),
    trigger_price      REAL,
    trigger_direction  TEXT    CHECK(trigger_direction IS NULL OR trigger_direction IN ('above','below')),
    created_at         REAL    NOT NULL,
    updated_at         REAL    NOT NULL,
    archived_at        REAL,
    UNIQUE(instrument_key, subcategory_id)
);
CREATE INDEX IF NOT EXISTS idx_watchlist_subcat     ON watchlist(subcategory_id);
CREATE INDEX IF NOT EXISTS idx_watchlist_instrument ON watchlist(instrument_key);
"""


def _default_db_path() -> Path:
    override = os.environ.get("TRADINGAGENTS_LEDGER_DB_PATH")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".tradingagents" / "db" / "ledger.db"


def make_trade_id(account_id: str, ib_exec_id: str) -> str:
    """Build the deterministic trade PK from account id and broker execution id."""
    return f"{account_id}__{ib_exec_id}"


def make_corp_action_id(account_id: str, con_id: int, ex_date: str, action_type: CorporateActionType) -> str:
    """Build the deterministic corporate-action PK from account, contract, ex-date, and action type."""
    return f"{account_id}__{con_id}__{ex_date}__{action_type.value}"


def make_cash_flow_id(account_id: str, currency: str, flow_dt: str, amount: float, flow_type: CashFlowType, native_id: str | None = None) -> str:
    """Prefer broker-provided native id; fall back to deterministic composite."""
    if native_id:
        return f"{account_id}__{native_id}"
    amt = f"{amount:.6f}"
    return f"{account_id}__{currency}__{flow_dt}__{flow_type.value}__{amt}"


@contextmanager
def open_db(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Open ledger DB with sane pragmas; init schema on first use."""
    with open_sqlite(path, _default_db_path, _init_schema) as conn:
        yield conn


_SEED_SUBCATEGORIES = [
    (1,  "Global Core Equity",       "#3b82f6", 1,  1, 1),
    (2,  "European Equity",          "#1e293b", 2,  1, 1),
    (3,  "Low Volatility / Quality", "#14b8a6", 3,  1, 1),
    (4,  "Satellites",               "#f59e0b", 4,  1, 1),
    (5,  "REITs",                    "#8b5cf6", 5,  1, 1),
    (6,  "Gold",                     "#ca8a04", 6,  1, 1),
    (7,  "Fixed Income",             "#64748b", 7,  1, 1),
    (8,  "Crypto",                   "#d946ef", 8,  1, 1),
    (9,  "Cash / Liquidity",         "#94a3b8", 9,  1, 1),
    (10, "Unassigned",               "#6b7280", 10, 1, 0),  # deletable=0
]


def seed_subcategories(conn: sqlite3.Connection) -> None:
    """Idempotently insert the 10 seed subcategory buckets. INSERT OR IGNORE = safe to re-run."""
    conn.executemany(
        "INSERT OR IGNORE INTO portfolio_subcategory(id, label, color_hex, sort_order, is_seed, deletable) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        _SEED_SUBCATEGORIES,
    )


def _init_schema(conn: sqlite3.Connection) -> None:
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    if current >= SCHEMA_VERSION:
        return
    conn.executescript(_SCHEMA_SQL)
    seed_subcategories(conn)
    if current < 5:
        _backfill_latest_broker_position_snapshot(conn)
    if current < 6:
        _backfill_latest_broker_equity_summary(conn)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


# ---------- writers ----------


def insert_trades(conn: sqlite3.Connection, trades: Iterable[TradeRow]) -> int:
    """Insert trade rows idempotently (``INSERT OR IGNORE`` on ``trade_id``); return rows inserted."""
    rows = []
    for t in trades:
        trade_id = make_trade_id(t.account_id, t.ib_exec_id)
        rows.append((
            trade_id, t.ib_exec_id, t.ib_order_id, t.account_id, t.con_id,
            t.symbol, t.isin, t.asset_class.value, t.listing_exchange,
            t.executing_exchange, t.currency, t.quantity_signed, t.trade_price,
            t.proceeds, t.ib_commission, t.taxes, t.other_fees, t.fx_rate_to_base,
            t.base_currency, t.trade_dt, t.settle_dt, t.order_dt,
            t.open_close.value if t.open_close else None,
            t.lot_id, t.buy_sell.value, t.notes, t.source, t.source_run_id,
            t.ingested_at,
        ))
    cur = conn.executemany(
        """
        INSERT OR IGNORE INTO ledger_trades (
            trade_id, ib_exec_id, ib_order_id, account_id, con_id,
            symbol, isin, asset_class, listing_exchange, executing_exchange,
            currency, quantity_signed, trade_price, proceeds, ib_commission,
            taxes, other_fees, fx_rate_to_base, base_currency,
            trade_dt, settle_dt, order_dt, open_close, lot_id, buy_sell,
            notes, source, source_run_id, ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    return cur.rowcount


def insert_corporate_actions(conn: sqlite3.Connection, actions: Iterable[CorporateAction]) -> int:
    """Insert corporate-action rows idempotently (``INSERT OR IGNORE``); return rows inserted."""
    rows = []
    for a in actions:
        action_id = make_corp_action_id(a.account_id, a.con_id, a.ex_date, a.action_type)
        rows.append((
            action_id, a.account_id, a.con_id, a.symbol, a.isin,
            a.action_type.value, a.ex_date, a.pay_date,
            a.ratio, a.cash_per_share, a.currency,
            a.quantity_delta, a.cash_delta, a.fx_rate_to_base,
            a.description, a.source, a.source_run_id, a.ingested_at,
        ))
    cur = conn.executemany(
        """
        INSERT OR IGNORE INTO ledger_corporate_actions (
            action_id, account_id, con_id, symbol, isin,
            action_type, ex_date, pay_date,
            ratio, cash_per_share, currency,
            quantity_delta, cash_delta, fx_rate_to_base,
            description, source, source_run_id, ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    return cur.rowcount


def insert_cash_flows(conn: sqlite3.Connection, flows: Iterable[CashFlow]) -> int:
    """Insert cash-flow rows idempotently (``INSERT OR IGNORE`` on ``flow_id``); return rows inserted."""
    rows = [
        (
            f.flow_id, f.account_id, f.currency, f.amount, f.flow_type.value,
            f.flow_dt, f.description, f.fx_rate_to_base,
            f.source, f.source_run_id, f.ingested_at,
        )
        for f in flows
    ]
    cur = conn.executemany(
        """
        INSERT OR IGNORE INTO ledger_cash_flows (
            flow_id, account_id, currency, amount, flow_type,
            flow_dt, description, fx_rate_to_base,
            source, source_run_id, ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    return cur.rowcount


def upsert_cash_report_snapshots(
    conn: sqlite3.Connection, entries: Iterable[CashReportEntry]
) -> int:
    """UPSERT IBKR CashReport ending-cash rows into ``cash_report_snapshot``.

    A re-pull for the same ``(as_of_date, account_id, currency)`` OVERWRITES the
    stored balance (and its provenance) rather than inserting a duplicate, so the
    snapshot always reflects the latest pull's authoritative endingCash. Rows that
    could not be keyed (missing as_of_date / account / currency) are dropped.
    Returns the number of rows inserted or updated.
    """
    rows = [
        (
            e.as_of_date, e.account_id, e.currency, e.level_of_detail,
            e.ending_cash, e.source_run_id, e.ingested_at,
        )
        for e in entries
        if e.as_of_date and e.account_id and e.currency
    ]
    if not rows:
        return 0
    cur = conn.executemany(
        """
        INSERT INTO cash_report_snapshot (
            as_of_date, account_id, currency, level_of_detail,
            ending_cash, source_run_id, ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(as_of_date, account_id, currency) DO UPDATE SET
            level_of_detail = excluded.level_of_detail,
            ending_cash     = excluded.ending_cash,
            source_run_id   = excluded.source_run_id,
            ingested_at     = excluded.ingested_at
        """,
        rows,
    )
    return cur.rowcount


def upsert_fx_rates(conn: sqlite3.Connection, rates: Iterable[FxRate]) -> int:
    """Upsert daily FX rates keyed by ``(date, currency, base_currency)``; return rows written."""
    rows = [(r.date, r.currency, r.base_currency, r.rate) for r in rates]
    cur = conn.executemany(
        """
        INSERT OR REPLACE INTO fx_rates_daily (date, currency, base_currency, rate)
        VALUES (?, ?, ?, ?)
        """,
        rows,
    )
    return cur.rowcount


def _optional_sum(values: Iterable[float | None]) -> float | None:
    present = [float(value) for value in values if value is not None]
    return sum(present) if present else None


def _canonical_broker_positions(positions: Iterable[Position]) -> list[dict]:
    """Collapse IBKR SUMMARY + LOT OpenPosition rows to one row per instrument/date."""
    grouped: dict[tuple[str, str, int], list[Position]] = {}
    for position in positions:
        if not position.report_date:
            continue
        key = (position.report_date, position.account_id, position.con_id)
        grouped.setdefault(key, []).append(position)

    canonical: list[dict] = []
    for (report_date, account_id, con_id), rows in grouped.items():
        summary_rows = [
            row
            for row in rows
            if (row.level_of_detail or "").upper() == "SUMMARY"
        ]
        if summary_rows:
            # A well-formed Flex report has exactly one SUMMARY row. Prefer the
            # largest non-zero row defensively if the source duplicates it.
            row = max(summary_rows, key=lambda item: abs(item.quantity))
            quantity = row.quantity
            cost_price = row.cost_price
            cost_basis = row.cost_basis
            close_price = row.close_price
            market_value = row.market_value
            unrealized_pnl = row.unrealized_pnl
            fx_rate = row.fx_rate_to_base
        else:
            # CSV imports and some hand-edited fixtures may carry only lot rows.
            # Aggregate additive money/quantity fields rather than selecting one
            # lot and understating the holding.
            row = rows[0]
            quantity = sum(item.quantity for item in rows)
            cost_basis = _optional_sum(item.cost_basis for item in rows)
            market_value = _optional_sum(item.market_value for item in rows)
            unrealized_pnl = _optional_sum(item.unrealized_pnl for item in rows)
            close_price = next(
                (item.close_price for item in rows if item.close_price is not None),
                None,
            )
            fx_rate = next(
                (
                    item.fx_rate_to_base
                    for item in rows
                    if item.fx_rate_to_base is not None
                ),
                None,
            )
            cost_price = (
                cost_basis / quantity
                if cost_basis is not None and abs(quantity) > 1e-12
                else next(
                    (item.cost_price for item in rows if item.cost_price is not None),
                    None,
                )
            )

        canonical.append(
            {
                "report_date": report_date,
                "account_id": account_id,
                "con_id": con_id,
                "symbol": row.symbol,
                "asset_class": row.asset_class.value,
                "currency": row.currency,
                "quantity": quantity,
                "cost_price": cost_price,
                "cost_basis_native": cost_basis,
                "close_price": close_price,
                "market_value_native": market_value,
                "unrealized_pnl_native": unrealized_pnl,
                "fx_rate_to_base": fx_rate,
            }
        )
    return canonical


def upsert_broker_position_snapshots(
    conn: sqlite3.Connection,
    positions: Iterable[Position],
    *,
    source_run_id: str,
    ingested_at: float,
) -> int:
    """Persist one canonical broker summary row per account/instrument/date."""
    rows = _canonical_broker_positions(positions)
    if not rows:
        return 0
    payload = [
        (
            row["report_date"],
            row["account_id"],
            row["con_id"],
            row["symbol"],
            row["asset_class"],
            row["currency"],
            row["quantity"],
            row["cost_price"],
            row["cost_basis_native"],
            row["close_price"],
            row["market_value_native"],
            row["unrealized_pnl_native"],
            row["fx_rate_to_base"],
            source_run_id,
            ingested_at,
        )
        for row in rows
    ]
    cur = conn.executemany(
        """
        INSERT OR REPLACE INTO broker_positions_snapshot (
            report_date, account_id, con_id, symbol, asset_class, currency,
            quantity, cost_price, cost_basis_native, close_price,
            market_value_native, unrealized_pnl_native, fx_rate_to_base,
            source_run_id, ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        payload,
    )
    return cur.rowcount


def upsert_broker_equity_summaries(
    conn: sqlite3.Connection,
    summaries: Iterable[EquitySummary],
) -> int:
    """Persist IBKR's exact base-currency NAV for each account/report date."""
    rows = [
        (
            summary.report_date,
            summary.account_id,
            summary.currency,
            summary.cash,
            summary.stock,
            summary.funds,
            summary.dividend_accruals,
            summary.interest_accruals,
            summary.total,
            summary.source_run_id,
            summary.ingested_at,
        )
        for summary in summaries
        if summary.report_date and summary.account_id and summary.currency
    ]
    if not rows:
        return 0
    cur = conn.executemany(
        """
        INSERT INTO broker_equity_summary (
            report_date, account_id, currency, cash, stock, funds,
            dividend_accruals, interest_accruals, total,
            source_run_id, ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(report_date, account_id) DO UPDATE SET
            currency = excluded.currency,
            cash = excluded.cash,
            stock = excluded.stock,
            funds = excluded.funds,
            dividend_accruals = excluded.dividend_accruals,
            interest_accruals = excluded.interest_accruals,
            total = excluded.total,
            source_run_id = excluded.source_run_id,
            ingested_at = excluded.ingested_at
        """,
        rows,
    )
    return cur.rowcount


def _backfill_latest_broker_position_snapshot(conn: sqlite3.Connection) -> int:
    """Best-effort v5 migration from the newest cached Activity Flex XML."""
    try:
        from tradingagents.dataflows.ibkr.flex_parser import parse_activity_xml

        row = conn.execute(
            """
            SELECT run_id, query_id, pulled_at, xml_path, xml_sha256
            FROM flex_pulls
            WHERE status = 'ok' AND position_count > 0
            ORDER BY pulled_at DESC
            LIMIT 1
            """
        ).fetchone()
        if row is None:
            return 0
        xml_path = Path(row["xml_path"])
        parsed = parse_activity_xml(
            xml_path.read_bytes(),
            run_id=row["run_id"],
            query_id=int(row["query_id"]),
            pulled_at=float(row["pulled_at"]),
            xml_path=str(xml_path),
            xml_sha256=row["xml_sha256"] or "",
        )
        return upsert_broker_position_snapshots(
            conn,
            parsed.positions,
            source_run_id=row["run_id"],
            ingested_at=float(row["pulled_at"]),
        )
    except Exception as exc:  # noqa: BLE001 - migration must not block DB access
        logger.warning("broker position snapshot backfill skipped: %s", exc)
        return 0


def _backfill_latest_broker_equity_summary(conn: sqlite3.Connection) -> int:
    """Best-effort v6 migration from the newest cached Activity Flex XML."""
    try:
        from tradingagents.dataflows.ibkr.flex_parser import parse_activity_xml

        rows = conn.execute(
            """
            SELECT run_id, query_id, pulled_at, xml_path, xml_sha256
            FROM flex_pulls
            WHERE status = 'ok'
            ORDER BY pulled_at DESC
            """
        ).fetchall()
        for row in rows:
            xml_path = Path(row["xml_path"])
            parsed = parse_activity_xml(
                xml_path.read_bytes(),
                run_id=row["run_id"],
                query_id=int(row["query_id"]),
                pulled_at=float(row["pulled_at"]),
                xml_path=str(xml_path),
                xml_sha256=row["xml_sha256"] or "",
            )
            if parsed.equity_summaries:
                return upsert_broker_equity_summaries(
                    conn,
                    parsed.equity_summaries,
                )
        return 0
    except Exception as exc:  # noqa: BLE001 - migration must not block DB access
        logger.warning("broker equity summary backfill skipped: %s", exc)
        return 0


def upsert_instruments(conn: sqlite3.Connection, infos: Iterable, now_ts: float | None = None) -> int:
    """Idempotent symbol -> conid + ISIN map. Latest row wins."""
    now_ts = now_ts or time.time()
    rows = []
    for i in infos:
        if i.con_id is None:
            continue
        rows.append((
            i.con_id, i.symbol, i.asset_class.value, i.description,
            i.isin, i.listing_exchange, i.multiplier, now_ts,
        ))
    if not rows:
        return 0
    cur = conn.executemany(
        """
        INSERT OR REPLACE INTO instruments (
            con_id, symbol, asset_class, description, isin,
            listing_exchange, multiplier, last_seen_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    return cur.rowcount


def record_flex_pull(conn: sqlite3.Connection, result: FlexPullResult) -> None:
    """Record (or replace) the audit row for one Flex pull, keyed by ``run_id``."""
    conn.execute(
        """
        INSERT OR REPLACE INTO flex_pulls (
            run_id, query_id, pulled_at, period_from, period_to,
            xml_path, xml_sha256,
            trade_count, ca_count, flow_count, position_count, fx_rate_count, instrument_count,
            status, error_message
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            result.run_id, result.query_id, result.pulled_at,
            result.period_from, result.period_to,
            result.xml_path, result.xml_sha256,
            len(result.trades), len(result.corporate_actions), len(result.cash_flows),
            len(result.positions), len(result.fx_rates), len(result.instruments),
            result.status, result.error_message,
        ),
    )


def write_pull_result(conn: sqlite3.Connection, result: FlexPullResult) -> dict:
    """Persist a Flex pull atomically. Returns counts of newly-inserted rows."""
    conn.execute("BEGIN")
    try:
        record_flex_pull(conn, result)
        upsert_instruments(conn, result.instruments)
        new_trades = insert_trades(conn, result.trades)
        new_ca = insert_corporate_actions(conn, result.corporate_actions)
        new_flows = insert_cash_flows(conn, result.cash_flows)
        new_fx = upsert_fx_rates(conn, result.fx_rates)
        new_cash_reports = upsert_cash_report_snapshots(conn, result.cash_reports)
        equity_summaries = upsert_broker_equity_summaries(
            conn,
            result.equity_summaries,
        )
        broker_positions = upsert_broker_position_snapshots(
            conn,
            result.positions,
            source_run_id=result.run_id,
            ingested_at=result.pulled_at,
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return {
        "new_trades": new_trades,
        "new_corporate_actions": new_ca,
        "new_cash_flows": new_flows,
        "fx_rates_upserted": new_fx,
        "cash_reports_upserted": new_cash_reports,
        "equity_summaries_upserted": equity_summaries,
        "broker_positions_upserted": broker_positions,
        "instruments_upserted": len(result.instruments),
        "positions_seen": len(result.positions),
    }


def replace_positions_snapshot(conn: sqlite3.Connection, as_of_date: str, account_id: str, rows: list[dict]) -> int:
    """Truncate snapshot for (as_of_date, account_id) and rewrite. Materialized view."""
    conn.execute(
        "DELETE FROM positions_snapshot WHERE as_of_date = ? AND account_id = ?",
        (as_of_date, account_id),
    )
    payload = [
        (
            as_of_date, account_id, r["con_id"], r["symbol"], r.get("isin"),
            r["asset_class"], r.get("listing_exchange"), r["currency"],
            r["quantity"], r["avg_cost_native"], r["avg_cost_base"],
            r["total_cost_basis_base"], r.get("realized_pnl_ytd_base", 0.0),
            r["lots_json"],
        )
        for r in rows
    ]
    cur = conn.executemany(
        """
        INSERT INTO positions_snapshot (
            as_of_date, account_id, con_id, symbol, isin,
            asset_class, listing_exchange, currency,
            quantity, avg_cost_native, avg_cost_base,
            total_cost_basis_base, realized_pnl_ytd_base, lots_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        payload,
    )
    return cur.rowcount


def write_reconciliation(conn: sqlite3.Connection, rows: list[dict]) -> int:
    """Append reconciliation diff rows for an as-of comparison; return rows written."""
    payload = [
        (
            r["reconciled_at"], r["as_of_date"], r["account_id"], r["con_id"],
            r["symbol"], r["ledger_qty"], r["ibkr_qty"], r["delta"],
            r["severity"], 0, r.get("notes"),
        )
        for r in rows
    ]
    cur = conn.executemany(
        """
        INSERT INTO reconciliation_log (
            reconciled_at, as_of_date, account_id, con_id, symbol,
            ledger_qty, ibkr_qty, delta, severity, resolved, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        payload,
    )
    return cur.rowcount


# ---------- readers ----------


def list_trades(
    conn: sqlite3.Connection,
    *,
    account_id: str | None = None,
    con_id: int | None = None,
    symbol: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
) -> list[dict]:
    """Return trades in execution order, filtered by account/contract/symbol/date window."""
    where: list[str] = []
    params: list = []
    if account_id:
        where.append("account_id = ?")
        params.append(account_id)
    if con_id is not None:
        where.append("con_id = ?")
        params.append(con_id)
    if symbol:
        where.append("symbol = ?")
        params.append(symbol)
    if from_date:
        where.append("trade_dt >= ?")
        params.append(from_date)
    if to_date:
        where.append("trade_dt <= ?")
        params.append(to_date)
    sql = "SELECT * FROM ledger_trades"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY trade_dt ASC, ib_exec_id ASC"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def get_instrument(conn: sqlite3.Connection, *, con_id: int | None = None, symbol: str | None = None) -> dict | None:
    """Look up an instrument by ``con_id`` (preferred) or latest-seen ``symbol``; return the row or ``None``."""
    if con_id is not None:
        row = conn.execute("SELECT * FROM instruments WHERE con_id = ?", (con_id,)).fetchone()
    elif symbol:
        row = conn.execute(
            "SELECT * FROM instruments WHERE symbol = ? ORDER BY last_seen_at DESC LIMIT 1",
            (symbol,),
        ).fetchone()
    else:
        return None
    return dict(row) if row else None


def get_positions_snapshot(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    as_of_date: str,
) -> list[dict]:
    """Return materialized positions for (account_id, as_of_date), ordered by cost basis desc."""
    rows = conn.execute(
        "SELECT con_id, symbol, asset_class, currency, listing_exchange, isin, "
        "quantity, avg_cost_native, avg_cost_base, total_cost_basis_base, "
        "realized_pnl_ytd_base, lots_json "
        "FROM positions_snapshot "
        "WHERE as_of_date = ? AND account_id = ? "
        "ORDER BY total_cost_basis_base DESC",
        (as_of_date, account_id),
    ).fetchall()
    return [dict(r) for r in rows]


def get_broker_positions_snapshot(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    as_of_date: str,
) -> dict[int, dict]:
    """Return the latest broker market/P&L snapshot on or before ``as_of_date``."""
    report_row = conn.execute(
        """
        SELECT MAX(report_date) AS report_date
        FROM broker_positions_snapshot
        WHERE account_id = ? AND report_date <= ?
        """,
        (account_id, as_of_date),
    ).fetchone()
    report_date = report_row["report_date"] if report_row else None
    if not report_date:
        return {}
    rows = conn.execute(
        """
        SELECT report_date, account_id, con_id, symbol, asset_class, currency,
               quantity, cost_price, cost_basis_native, close_price,
               market_value_native, unrealized_pnl_native, fx_rate_to_base,
               source_run_id, ingested_at
        FROM broker_positions_snapshot
        WHERE account_id = ? AND report_date = ?
        """,
        (account_id, report_date),
    ).fetchall()
    return {int(row["con_id"]): dict(row) for row in rows}


def get_broker_equity_summary(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    as_of_date: str | None = None,
) -> dict | None:
    """Return IBKR's latest exact account NAV on or before ``as_of_date``."""
    if as_of_date:
        row = conn.execute(
            """
            SELECT *
            FROM broker_equity_summary
            WHERE account_id = ? AND report_date <= ?
            ORDER BY report_date DESC
            LIMIT 1
            """,
            (account_id, as_of_date),
        ).fetchone()
    else:
        row = conn.execute(
            """
            SELECT *
            FROM broker_equity_summary
            WHERE account_id = ?
            ORDER BY report_date DESC
            LIMIT 1
            """,
            (account_id,),
        ).fetchone()
    return dict(row) if row else None


def get_latest_reconciliation(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    as_of_date: str,
) -> list[dict]:
    """Return latest reconciliation_log row per con_id for (account_id, as_of_date).

    Multiple rows for the same con_id can exist (re-runs); the newest by
    reconciled_at wins. Returns an empty list when no reconciliation has been
    recorded — caller treats this as reconciled=False (D-02).
    """
    rows = conn.execute(
        "SELECT con_id, symbol, severity, ledger_qty, ibkr_qty, delta, reconciled_at, notes "
        "FROM reconciliation_log "
        "WHERE account_id = ? AND as_of_date = ? "
        "ORDER BY reconciled_at DESC",
        (account_id, as_of_date),
    ).fetchall()
    latest: dict[int, dict] = {}
    for r in rows:
        if r["con_id"] not in latest:
            latest[r["con_id"]] = dict(r)
    return list(latest.values())


def get_zero_trade_conids(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    as_of_date: str,
) -> set[int]:
    """SQ-0 residual set: con_ids in positions_snapshot with zero matching ledger_trades.

    Mirrors the dynamic computation in cli/ledger.py:show_drift (lines 298-308).
    Used by build_cycle_context to exclude pre-Flex purchases from the strict
    reconciled diff (D-05). No hand-coded constant — fully data-derived (A2).
    """
    rows = conn.execute(
        "SELECT DISTINCT p.con_id FROM positions_snapshot p "
        "WHERE p.as_of_date = ? AND p.account_id = ? AND NOT EXISTS ("
        "  SELECT 1 FROM ledger_trades t "
        "  WHERE t.con_id = p.con_id AND t.account_id = p.account_id"
        ")",
        (as_of_date, account_id),
    ).fetchall()
    return {r["con_id"] for r in rows}


def get_cash_flows(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    as_of_date: str | None = None,
) -> list[dict]:
    """Return ``ledger_cash_flows`` rows for an account, oldest first.

    A cash balance is a *running total*, so when ``as_of_date`` is given this
    returns the cumulative set of flows on or before that date (not a single
    day's activity). ``flow_dt`` is stored in mixed ``YYYY-MM-DD`` and
    ``YYYY-MM-DD HH:MM:SS`` shapes, so the upper bound compares on the 10-char
    date prefix only — otherwise a same-day ``... 20:20:00`` timestamp would
    sort *after* a bare ``as_of_date`` and be dropped.

    Read-only: does not touch trade-derived tables. Cash aggregation over these
    rows lives in :mod:`tradingagents.cycle.cash`.
    """
    sql = (
        "SELECT flow_id, account_id, currency, amount, flow_type, flow_dt, "
        "description, fx_rate_to_base "
        "FROM ledger_cash_flows WHERE account_id = ?"
    )
    params: list = [account_id]
    if as_of_date:
        sql += " AND substr(flow_dt, 1, 10) <= ?"
        params.append(as_of_date)
    sql += " ORDER BY flow_dt ASC, flow_id ASC"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def get_cash_report_snapshot(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    as_of_date: str | None = None,
) -> list[dict]:
    """Return IBKR CashReport ending-cash rows for the most recent snapshot.

    A cash balance is a *point-in-time* value, so this resolves the single most
    recent ``as_of_date`` on or before the requested ``as_of_date`` (or the
    overall latest when ``as_of_date`` is None) and returns ALL currency rows for
    exactly that date — so the per-currency natives and the ``BASE_SUMMARY`` total
    always come from the same consistent pull, never a mix across dates.

    Returns ``[]`` when no snapshot exists for the account (the caller then falls
    back to the ``ledger_cash_flows`` reconstruction). Read-only.
    """
    if as_of_date:
        row = conn.execute(
            "SELECT MAX(as_of_date) AS d FROM cash_report_snapshot "
            "WHERE account_id = ? AND as_of_date <= ?",
            (account_id, as_of_date),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT MAX(as_of_date) AS d FROM cash_report_snapshot WHERE account_id = ?",
            (account_id,),
        ).fetchone()
    resolved = row["d"] if row and row["d"] else None
    if not resolved:
        return []
    rows = conn.execute(
        "SELECT as_of_date, account_id, currency, level_of_detail, ending_cash, "
        "source_run_id, ingested_at FROM cash_report_snapshot "
        "WHERE account_id = ? AND as_of_date = ? ORDER BY currency",
        (account_id, resolved),
    ).fetchall()
    return [dict(r) for r in rows]


def get_base_currency(conn: sqlite3.Connection, *, account_id: str) -> str | None:
    """Resolve the reporting base currency for an account — derived, never hardcoded.

    The base currency is whatever IBKR stamped on this account's trades
    (``ledger_trades.base_currency``, a NOT NULL column). When the account has
    no trades yet, fall back to the global ``fx_rates_daily.base_currency``.
    Returns ``None`` when neither source can answer (fresh/empty ledger) — the
    caller then treats every currency as unconvertible (degraded) rather than
    guessing a base.
    """
    row = conn.execute(
        "SELECT base_currency FROM ledger_trades WHERE account_id = ? "
        "GROUP BY base_currency ORDER BY COUNT(*) DESC LIMIT 1",
        (account_id,),
    ).fetchone()
    if row and row["base_currency"]:
        return row["base_currency"]
    row = conn.execute(
        "SELECT base_currency FROM fx_rates_daily "
        "GROUP BY base_currency ORDER BY COUNT(*) DESC LIMIT 1"
    ).fetchone()
    if row and row["base_currency"]:
        return row["base_currency"]
    return None


# ---------- subcategory taxonomy ----------


def list_subcategories(conn: sqlite3.Connection) -> list[dict]:
    """Return all subcategory buckets ordered by sort_order."""
    rows = conn.execute(
        "SELECT id, label, color_hex, sort_order, is_seed, deletable "
        "FROM portfolio_subcategory ORDER BY sort_order"
    ).fetchall()
    return [dict(r) for r in rows]


def get_subcategory(conn: sqlite3.Connection, id: int) -> dict | None:
    """Return a single subcategory by id, or None."""
    row = conn.execute(
        "SELECT id, label, color_hex, sort_order, is_seed, deletable "
        "FROM portfolio_subcategory WHERE id = ?", (id,)
    ).fetchone()
    return dict(row) if row else None


def get_subcategory_by_label(conn: sqlite3.Connection, label: str) -> dict | None:
    """Return a single subcategory by label (case-sensitive), or None."""
    row = conn.execute(
        "SELECT id, label, color_hex, sort_order, is_seed, deletable "
        "FROM portfolio_subcategory WHERE label = ?", (label,)
    ).fetchone()
    return dict(row) if row else None


def get_unassigned_id(conn: sqlite3.Connection) -> int:
    """Return the id of the reserved 'Unassigned' bucket."""
    row = conn.execute(
        "SELECT id FROM portfolio_subcategory WHERE label = 'Unassigned'"
    ).fetchone()
    if not row:
        raise RuntimeError("Unassigned bucket not found - run seed_subcategories first")
    return row["id"]


def create_subcategory(conn: sqlite3.Connection, label: str, color_hex: str) -> dict:
    """Create a new user bucket, appended at the end of sort_order. Returns the created row."""
    max_order = conn.execute(
        "SELECT COALESCE(MAX(sort_order), 0) FROM portfolio_subcategory"
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO portfolio_subcategory(label, color_hex, sort_order, is_seed, deletable) "
        "VALUES (?, ?, ?, 0, 1)",
        (label, color_hex, max_order + 1),
    )
    return dict(conn.execute(
        "SELECT id, label, color_hex, sort_order, is_seed, deletable "
        "FROM portfolio_subcategory WHERE label = ?", (label,)
    ).fetchone())


def update_subcategory(
    conn: sqlite3.Connection,
    id: int,
    *,
    label: str | None = None,
    color_hex: str | None = None,
    sort_order: int | None = None,
) -> dict | None:
    """Update label / color_hex / sort_order on an existing bucket. Returns updated row or None."""
    parts: list[str] = []
    params: list = []
    if label is not None:
        parts.append("label = ?")
        params.append(label)
    if color_hex is not None:
        parts.append("color_hex = ?")
        params.append(color_hex)
    if sort_order is not None:
        parts.append("sort_order = ?")
        params.append(sort_order)
    if not parts:
        return get_subcategory(conn, id)
    params.append(id)
    conn.execute(f"UPDATE portfolio_subcategory SET {', '.join(parts)} WHERE id = ?", params)
    return get_subcategory(conn, id)


def delete_subcategory(conn: sqlite3.Connection, id: int) -> None:
    """Delete a bucket; reassigns its instrument_subcategory rows to Unassigned.

    Raises ValueError if the bucket is not deletable (Unassigned).
    """
    bucket = get_subcategory(conn, id)
    if bucket is None:
        raise KeyError(f"Subcategory id={id} not found")
    if not bucket["deletable"]:
        raise ValueError(f"Subcategory '{bucket['label']}' (id={id}) is not deletable")
    unassigned_id = get_unassigned_id(conn)
    conn.execute(
        "UPDATE instrument_subcategory SET subcategory_id = ?, source = 'auto', updated_at = ? "
        "WHERE subcategory_id = ?",
        (unassigned_id, time.time(), id),
    )
    conn.execute("DELETE FROM portfolio_subcategory WHERE id = ?", (id,))


def get_instrument_subcategories(conn: sqlite3.Connection) -> dict[str, dict]:
    """Return all instrument->subcategory mappings keyed by instrument_key, joined to the bucket."""
    rows = conn.execute(
        "SELECT i.instrument_key, i.subcategory_id, i.source, i.updated_at, "
        "s.label, s.color_hex, s.sort_order "
        "FROM instrument_subcategory i "
        "JOIN portfolio_subcategory s ON s.id = i.subcategory_id"
    ).fetchall()
    return {r["instrument_key"]: dict(r) for r in rows}


def set_instrument_subcategory(
    conn: sqlite3.Connection,
    instrument_key: str,
    subcategory_id: int,
    source: str,
) -> None:
    """UPSERT an instrument->subcategory mapping."""
    conn.execute(
        "INSERT INTO instrument_subcategory(instrument_key, subcategory_id, source, updated_at) "
        "VALUES (?, ?, ?, ?) "
        "ON CONFLICT(instrument_key) DO UPDATE SET "
        "subcategory_id = excluded.subcategory_id, source = excluded.source, updated_at = excluded.updated_at",
        (instrument_key, subcategory_id, source, time.time()),
    )


# ---------- watchlist (stored watch intents; D14 trigger evaluation is out of scope) ----------


def create_watchlist_entry(
    conn: sqlite3.Connection,
    *,
    instrument_key: str,
    symbol: str,
    isin: str | None = None,
    subcategory_id: int | None = None,
    thesis_note: str = "",
    trigger_price: float | None = None,
    trigger_direction: str | None = None,
) -> dict:
    """Insert a watchlist row and return it.

    When ``subcategory_id`` is None it resolves to the real 'Unassigned' bucket
    id (never a NULL). This is the non-null sentinel the ``UNIQUE(instrument_key,
    subcategory_id)`` key relies on: SQLite treats NULLs as distinct in UNIQUE
    keys, so storing NULL would silently defeat dedup. Using the concrete
    Unassigned id keeps both the FK and the dedup key well-defined — the same
    instrument in two *different* buckets is allowed; the same instrument twice
    in the *same* bucket raises ``sqlite3.IntegrityError``.
    """
    now = time.time()
    if subcategory_id is None:
        subcategory_id = get_unassigned_id(conn)
    cur = conn.execute(
        "INSERT INTO watchlist("
        "instrument_key, symbol, isin, subcategory_id, thesis_note, "
        "trigger_price, trigger_direction, created_at, updated_at"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            instrument_key, symbol, isin, subcategory_id, thesis_note,
            trigger_price, trigger_direction, now, now,
        ),
    )
    return get_watchlist_entry(conn, cur.lastrowid)  # type: ignore[return-value]


def get_watchlist_entry(conn: sqlite3.Connection, watchlist_id: int) -> dict | None:
    """Return the watchlist row for ``watchlist_id``, or ``None`` if absent."""
    row = conn.execute(
        "SELECT * FROM watchlist WHERE watchlist_id = ?", (watchlist_id,)
    ).fetchone()
    return dict(row) if row else None


def list_watchlist(
    conn: sqlite3.Connection,
    *,
    subcategory_id: int | None = None,
    include_archived: bool = False,
) -> list[dict]:
    """Return watchlist rows, newest first. Active-only unless ``include_archived``."""
    where: list[str] = []
    params: list = []
    if subcategory_id is not None:
        where.append("subcategory_id = ?")
        params.append(subcategory_id)
    if not include_archived:
        where.append("archived_at IS NULL")
    sql = "SELECT * FROM watchlist"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY created_at DESC, watchlist_id DESC"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def update_watchlist_entry(
    conn: sqlite3.Connection,
    watchlist_id: int,
    *,
    subcategory_id: object = _UNSET,
    thesis_note: object = _UNSET,
    trigger_price: object = _UNSET,
    trigger_direction: object = _UNSET,
    archived_at: object = _UNSET,
) -> dict | None:
    """Partial update: only fields passed (not ``_UNSET``) are written.

    Column names come from a fixed whitelist; every user value is bound as a
    parameter (no SQL string interpolation of input). Passing an explicit None
    clears a nullable column; omitting it leaves the column untouched. Raises
    ``sqlite3.IntegrityError`` if the new ``(instrument_key, subcategory_id)``
    collides with an existing row.
    """
    parts: list[str] = []
    params: list = []
    if subcategory_id is not _UNSET:
        parts.append("subcategory_id = ?")
        params.append(subcategory_id)
    if thesis_note is not _UNSET:
        parts.append("thesis_note = ?")
        params.append(thesis_note)
    if trigger_price is not _UNSET:
        parts.append("trigger_price = ?")
        params.append(trigger_price)
    if trigger_direction is not _UNSET:
        parts.append("trigger_direction = ?")
        params.append(trigger_direction)
    if archived_at is not _UNSET:
        parts.append("archived_at = ?")
        params.append(archived_at)
    if not parts:
        return get_watchlist_entry(conn, watchlist_id)
    parts.append("updated_at = ?")
    params.append(time.time())
    params.append(watchlist_id)
    conn.execute(
        f"UPDATE watchlist SET {', '.join(parts)} WHERE watchlist_id = ?", params
    )
    return get_watchlist_entry(conn, watchlist_id)


def delete_watchlist_entry(conn: sqlite3.Connection, watchlist_id: int) -> bool:
    """Hard-delete a watchlist row. Returns True iff a row was removed."""
    cur = conn.execute("DELETE FROM watchlist WHERE watchlist_id = ?", (watchlist_id,))
    return cur.rowcount == 1
