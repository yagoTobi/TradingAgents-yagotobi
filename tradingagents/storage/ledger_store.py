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

import os
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Iterable, Iterator, Optional

from tradingagents.dataflows.ibkr.models import (
    AssetClass,
    BuySell,
    CashFlow,
    CashFlowType,
    CorporateAction,
    CorporateActionType,
    FlexPullResult,
    FxRate,
    OpenClose,
    Position,
    TradeRow,
)


SCHEMA_VERSION = 1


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
"""


def _default_db_path() -> Path:
    override = os.environ.get("TRADINGAGENTS_LEDGER_DB_PATH")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".tradingagents" / "db" / "ledger.db"


def make_pull_run_id(query_id: int, period_from: Optional[str], period_to: Optional[str], started_at: float) -> str:
    """Human-readable pull id, greppable in ``flex_pulls`` and as XML filename."""
    pf = (period_from or "today").replace("-", "")
    pt = (period_to or pf).replace("-", "")
    return f"flex_{query_id}_{pf}_{pt}_{int(started_at)}"


def make_trade_id(account_id: str, ib_exec_id: str) -> str:
    return f"{account_id}__{ib_exec_id}"


def make_corp_action_id(account_id: str, con_id: int, ex_date: str, action_type: CorporateActionType) -> str:
    return f"{account_id}__{con_id}__{ex_date}__{action_type.value}"


def make_cash_flow_id(account_id: str, currency: str, flow_dt: str, amount: float, flow_type: CashFlowType, native_id: Optional[str] = None) -> str:
    """Prefer broker-provided native id; fall back to deterministic composite."""
    if native_id:
        return f"{account_id}__{native_id}"
    amt = f"{amount:.6f}"
    return f"{account_id}__{currency}__{flow_dt}__{flow_type.value}__{amt}"


@contextmanager
def open_db(path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    """Open ledger DB with sane pragmas; init schema on first use."""
    path = path or _default_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), isolation_level=None)  # autocommit; explicit txns
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA synchronous = NORMAL")
        _init_schema(conn)
        yield conn
    finally:
        conn.close()


def _init_schema(conn: sqlite3.Connection) -> None:
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    if current >= SCHEMA_VERSION:
        return
    conn.executescript(_SCHEMA_SQL)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


# ---------- writers ----------


def insert_trades(conn: sqlite3.Connection, trades: Iterable[TradeRow]) -> int:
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


def upsert_fx_rates(conn: sqlite3.Connection, rates: Iterable[FxRate]) -> int:
    rows = [(r.date, r.currency, r.base_currency, r.rate) for r in rates]
    cur = conn.executemany(
        """
        INSERT OR REPLACE INTO fx_rates_daily (date, currency, base_currency, rate)
        VALUES (?, ?, ?, ?)
        """,
        rows,
    )
    return cur.rowcount


def upsert_instruments(conn: sqlite3.Connection, infos: Iterable, now_ts: Optional[float] = None) -> int:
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
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return {
        "new_trades": new_trades,
        "new_corporate_actions": new_ca,
        "new_cash_flows": new_flows,
        "fx_rates_upserted": new_fx,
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
    account_id: Optional[str] = None,
    con_id: Optional[int] = None,
    symbol: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
) -> list[dict]:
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


def get_instrument(conn: sqlite3.Connection, *, con_id: Optional[int] = None, symbol: Optional[str] = None) -> Optional[dict]:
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


class LedgerStore:
    """Optional stateful wrapper for callers that prefer OO style."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self._path = path or _default_db_path()

    @contextmanager
    def conn(self) -> Iterator[sqlite3.Connection]:
        with open_db(self._path) as c:
            yield c
