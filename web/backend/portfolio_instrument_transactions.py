"""Instrument transaction history for one holding (cockpit T24).

Fetches trades and corporate actions from the ledger for a single instrument,
identified by instrument_key (ISIN or ``SYM:<symbol>`` for ISIN-less positions).

``ledger_cash_flows`` has no per-instrument FK in this schema version; cash
flows are account-level and are NOT included here. The endpoint returns an
explicit empty list so the frontend knows the schema limitation without
treating it as a failure.

Never raises for callers — all failure paths return the empty shape.
"""

from __future__ import annotations

import logging
import re

from tradingagents.storage import ledger_store

logger = logging.getLogger(__name__)

# Mirrors sanitizeInstrumentKey.ts: allow the exact same char set + length.
_KEY_RE = re.compile(r"^[A-Za-z0-9._\-\^=+:]{1,40}$")

_TRADE_COLS = (
    "trade_dt",
    "buy_sell",
    "quantity_signed",
    "trade_price",
    "currency",
    "proceeds",
    "ib_commission",
)

_CA_COLS = (
    "ex_date",
    "action_type",
    "description",
    "quantity_delta",
    "cash_delta",
    "currency",
)


def _valid_key(instrument_key: str) -> bool:
    if not isinstance(instrument_key, str):
        return False
    if not _KEY_RE.match(instrument_key):
        return False
    if re.match(r"^\.+$", instrument_key):  # noqa: SIM103  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
        return False
    return True


def _parse_key(instrument_key: str) -> tuple[str | None, str | None]:
    """Return ``(isin, symbol)`` — exactly one is non-None."""
    if instrument_key.startswith("SYM:"):
        return None, instrument_key[4:]
    return instrument_key, None


def _fetch_trades(
    conn,
    *,
    isin: str | None,
    symbol: str | None,
    account_id: str | None,
) -> list[dict]:
    where: list[str] = []
    params: list = []
    if isin:
        where.append("isin = ?")
        params.append(isin)
    elif symbol:
        where.append("symbol = ?")
        params.append(symbol)
    if account_id:
        where.append("account_id = ?")
        params.append(account_id)
    sql = f"SELECT {', '.join(_TRADE_COLS)} FROM ledger_trades"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY trade_dt ASC, trade_id ASC"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _fetch_corporate_actions(
    conn,
    *,
    isin: str | None,
    symbol: str | None,
    account_id: str | None,
) -> list[dict]:
    where: list[str] = []
    params: list = []
    if isin:
        where.append("isin = ?")
        params.append(isin)
    elif symbol:
        where.append("symbol = ?")
        params.append(symbol)
    if account_id:
        where.append("account_id = ?")
        params.append(account_id)
    sql = f"SELECT {', '.join(_CA_COLS)} FROM ledger_corporate_actions"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY ex_date ASC, action_id ASC"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def empty_instrument_transactions(instrument_key: str) -> dict:
    """Safe-degraded shape: empty lists, instrument_key echoed back."""
    return {
        "instrument_key": instrument_key,
        "trades": [],
        "corporate_actions": [],
    }


def fetch_instrument_transactions(
    instrument_key: str,
    account_id: str | None = None,
) -> dict:
    """Return trades + corporate actions for one instrument.

    Keyed by ISIN (preferred) or symbol. Returns the empty shape on any DB
    error so callers always receive a valid dict.
    """
    if not _valid_key(instrument_key):
        return empty_instrument_transactions(instrument_key)
    isin, symbol = _parse_key(instrument_key)
    try:
        with ledger_store.open_db() as conn:
            trades = _fetch_trades(conn, isin=isin, symbol=symbol, account_id=account_id)
            corp_actions = _fetch_corporate_actions(
                conn, isin=isin, symbol=symbol, account_id=account_id
            )
    except Exception as exc:
        logger.warning("fetch_instrument_transactions(%r) error: %s", instrument_key, exc)
        return empty_instrument_transactions(instrument_key)
    return {
        "instrument_key": instrument_key,
        "trades": trades,
        "corporate_actions": corp_actions,
    }
