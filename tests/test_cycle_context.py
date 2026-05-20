"""Unit tests for tradingagents/cycle/context.py — CycleContext dataclass,
PortfolioContext, MemoryView, and build_cycle_context factory.

Wave 0: stubs (this file). Wave 1: implementation fills the test bodies
in lock-step with the production code.
"""
from __future__ import annotations

from dataclasses import fields, is_dataclass
from pathlib import Path
import time

import pytest

from tradingagents.dataflows.ibkr.models import (
    AssetClass,
    BuySell,
    OpenClose,
    TradeRow,
)
from tradingagents.storage import ledger_store


# ---------- shared helpers ----------


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "ledger.db"


def _position_row(
    *,
    account_id: str = "U1",
    con_id: int = 1,
    symbol: str = "AAPL",
    asset_class: str = "STK",
    currency: str = "USD",
    quantity: float = 10.0,
    total_cost_basis_base: float = 1500.0,
    as_of_date: str = "2026-05-15",
) -> dict:
    """Mirror the dict shape replace_positions_snapshot expects in `rows`."""
    return {
        "con_id": con_id,
        "symbol": symbol,
        "asset_class": asset_class,
        "currency": currency,
        "listing_exchange": "NASDAQ",
        "isin": None,
        "quantity": quantity,
        "avg_cost_native": 150.0,
        "avg_cost_base": 135.0,
        "total_cost_basis_base": total_cost_basis_base,
        "realized_pnl_ytd_base": 0.0,
        "lots_json": "[]",
    }


def _recon_row(
    *,
    account_id: str = "U1",
    con_id: int = 1,
    symbol: str = "AAPL",
    as_of_date: str = "2026-05-15",
    severity: str = "OK",
    ledger_qty: float = 10.0,
    ibkr_qty: float = 10.0,
    delta: float = 0.0,
    notes: str = "",
) -> dict:
    """Mirror the dict shape write_reconciliation expects in `rows`.

    write_reconciliation signature is (conn, rows) ONLY — every row dict must
    carry as_of_date, account_id, reconciled_at, severity, delta inline.
    """
    return {
        "reconciled_at": time.time(),
        "as_of_date": as_of_date,
        "account_id": account_id,
        "con_id": con_id,
        "symbol": symbol,
        "ledger_qty": ledger_qty,
        "ibkr_qty": ibkr_qty,
        "delta": delta,
        "severity": severity,
        "notes": notes,
    }


def _trade(
    ib_exec_id: str = "EX-1",
    *,
    qty: float = 10.0,
    price: float = 100.0,
    account_id: str = "U1",
    con_id: int = 1,
    symbol: str = "AAPL",
    trade_dt: str = "2026-04-24 10:00:00",
) -> TradeRow:
    """Lift-and-shift of tests/test_ledger_store.py:32 _trade() factory.

    Lets cycle-context tests seed a matching ledger_trades row so the SQ-0
    anti-join in get_zero_trade_conids does NOT auto-exclude the con_id.
    """
    return TradeRow(
        account_id=account_id,
        ib_exec_id=ib_exec_id,
        con_id=con_id,
        symbol=symbol,
        asset_class=AssetClass.STK,
        currency="USD",
        base_currency="EUR",
        quantity_signed=qty,
        trade_price=price,
        proceeds=-qty * price,
        ib_commission=-1.0,
        fx_rate_to_base=0.9,
        trade_dt=trade_dt,
        buy_sell=BuySell.BUY if qty >= 0 else BuySell.SELL,
        source="flex_tcf",
        source_run_id="run-1",
        ingested_at=time.time(),
        open_close=OpenClose.OPEN,
    )


def _seed_position(conn, *, as_of_date: str, account_id: str, rows: list[dict]) -> None:
    """Wraps ledger_store.replace_positions_snapshot.

    Real signature (verified ledger_store.py:411): positional args, kwarg `rows`.
    """
    ledger_store.replace_positions_snapshot(
        conn, as_of_date, account_id, rows,
    )


def _seed_recon(conn, *, rows: list[dict]) -> None:
    """Wraps ledger_store.write_reconciliation.

    Real signature (verified ledger_store.py:441): (conn, rows) ONLY. The
    per-row dict carries as_of_date / account_id / reconciled_at inline.
    Use _recon_row() to build correctly-shaped dicts.
    """
    ledger_store.write_reconciliation(conn, rows)


def _seed_trade(
    conn,
    *,
    account_id: str = "U1",
    con_id: int = 1,
    symbol: str = "AAPL",
    ib_exec_id: str = "EX-1",
) -> None:
    """Insert a minimal trade row so the SQ-0 anti-join does NOT flag this con_id.

    Uses ledger_store.insert_trades (existing M1 writer) with the verified
    TradeRow shape from tests/test_ledger_store.py:32.
    """
    ledger_store.insert_trades(
        conn,
        [_trade(ib_exec_id=ib_exec_id, account_id=account_id,
                con_id=con_id, symbol=symbol)],
    )


# ---------- tests ----------


@pytest.mark.unit
def test_dataclass_shape():
    from tradingagents.cycle.context import CycleContext
    assert is_dataclass(CycleContext)
    names = {f.name for f in fields(CycleContext)}
    assert names == {"portfolio", "prices", "memory", "reconciled"}


@pytest.mark.unit
def test_factory_no_shared_state(db_path, monkeypatch):
    pytest.fail("Wave 0 stub — Wave 1 implements")


@pytest.mark.unit
def test_positions_from_snapshot(db_path, monkeypatch):
    pytest.fail("Wave 0 stub — Wave 1 implements")


@pytest.mark.unit
def test_memory_view_recent(tmp_path, monkeypatch):
    pytest.fail("Wave 0 stub — Wave 1 implements")


@pytest.mark.unit
def test_reconciled_flag_blocker_logic(db_path, monkeypatch):
    pytest.fail("Wave 0 stub — Wave 1 implements")


@pytest.mark.unit
def test_reconciled_false_does_not_raise(db_path, monkeypatch):
    pytest.fail("Wave 0 stub — Wave 1 implements")


@pytest.mark.unit
def test_no_persistence_surface():
    from tradingagents.cycle.context import CycleContext
    # CYCL-10: no hash, no DB-write methods on the dataclass
    forbidden = {"to_db_row", "save", "serialize", "to_json", "from_db_row"}
    assert not (forbidden & set(dir(CycleContext))), (
        f"CycleContext exposes persistence surface: {forbidden & set(dir(CycleContext))}"
    )
    # Mutable dataclass: __hash__ must be None (default for non-frozen dataclasses)
    assert CycleContext.__hash__ is None


@pytest.mark.unit
def test_no_recon_row_means_unreconciled(db_path, monkeypatch):
    pytest.fail("Wave 0 stub — Wave 1 implements")


@pytest.mark.unit
def test_fund_and_sq0_excluded(db_path, monkeypatch):
    pytest.fail("Wave 0 stub — Wave 1 implements")


@pytest.mark.unit
def test_as_of_date_default_weekend_rollback(monkeypatch):
    pytest.fail("Wave 0 stub — Wave 1 implements")


@pytest.mark.unit
def test_memory_view_read_only():
    from tradingagents.cycle.context import MemoryView
    method_names = {n for n in dir(MemoryView) if not n.startswith("_")}
    forbidden = {"write", "append", "save", "add", "delete", "remove", "update"}
    assert not (forbidden & method_names), (
        f"MemoryView exposes write surface: {forbidden & method_names}"
    )
    assert "recent" in method_names
