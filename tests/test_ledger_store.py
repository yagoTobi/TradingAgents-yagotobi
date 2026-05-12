"""Tests for the append-only ledger SQLite store.

Covers schema bootstrap, idempotent inserts, deterministic id derivation,
and the atomicity guarantee of ``write_pull_result`` (rolls back on
failure mid-transaction).
"""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

import pytest

from tradingagents.dataflows.ibkr.models import (
    AssetClass,
    BuySell,
    CashFlow,
    CashFlowType,
    CorporateAction,
    CorporateActionType,
    FlexPullResult,
    FxRate,
    InstrumentInfo,
    OpenClose,
    Position,
    TradeRow,
)
from tradingagents.storage import ledger_store


def _trade(ib_exec_id: str = "EX-1", *, qty: float = 10.0, price: float = 100.0,
           account_id: str = "U1", con_id: int = 1, symbol: str = "AAPL",
           commission: float = -1.0, fx: float = 0.9,
           trade_dt: str = "2026-04-24 10:00:00") -> TradeRow:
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
        ib_commission=commission,
        fx_rate_to_base=fx,
        trade_dt=trade_dt,
        buy_sell=BuySell.BUY if qty >= 0 else BuySell.SELL,
        source="flex_tcf",
        source_run_id="run-1",
        ingested_at=time.time(),
        open_close=OpenClose.OPEN,
    )


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "ledger.db"


@pytest.mark.unit
def test_open_db_initialises_schema(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        assert version == ledger_store.SCHEMA_VERSION
        # Sanity: required tables exist
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        for required in (
            "ledger_trades", "ledger_corporate_actions", "ledger_cash_flows",
            "flex_pulls", "positions_snapshot", "fx_rates_daily",
            "instruments", "reconciliation_log",
        ):
            assert required in tables


@pytest.mark.unit
def test_insert_trades_is_idempotent(db_path: Path):
    """Same ib_exec_id inserted twice should land once (INSERT OR IGNORE)."""
    with ledger_store.open_db(db_path) as conn:
        first = ledger_store.insert_trades(conn, [_trade("EX-A"), _trade("EX-B")])
        assert first == 2
        second = ledger_store.insert_trades(conn, [_trade("EX-A"), _trade("EX-C")])
        # Only EX-C is new; EX-A is dup-ignored
        assert second == 1
        rows = ledger_store.list_trades(conn, account_id="U1")
        assert {r["ib_exec_id"] for r in rows} == {"EX-A", "EX-B", "EX-C"}


@pytest.mark.unit
def test_make_trade_id_is_deterministic_per_account_and_exec():
    a = ledger_store.make_trade_id("U1", "EX-1")
    b = ledger_store.make_trade_id("U1", "EX-1")
    c = ledger_store.make_trade_id("U2", "EX-1")
    assert a == b
    assert a != c


@pytest.mark.unit
def test_make_cash_flow_id_prefers_native_id():
    native = ledger_store.make_cash_flow_id(
        "U1", "USD", "2026-03-01", 100.0, CashFlowType.DEPOSIT, native_id="TX-1",
    )
    assert native == "U1__TX-1"

    # Without native id, derived from composite — same input -> same id
    a = ledger_store.make_cash_flow_id("U1", "USD", "2026-03-01", 100.0, CashFlowType.DEPOSIT)
    b = ledger_store.make_cash_flow_id("U1", "USD", "2026-03-01", 100.0, CashFlowType.DEPOSIT)
    assert a == b
    # Different amount -> different id
    c = ledger_store.make_cash_flow_id("U1", "USD", "2026-03-01", 200.0, CashFlowType.DEPOSIT)
    assert a != c


@pytest.mark.unit
def test_list_trades_filters_by_account_symbol_and_date(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [
            _trade("EX-1", trade_dt="2026-01-10 09:00:00", symbol="AAPL"),
            _trade("EX-2", trade_dt="2026-02-10 09:00:00", symbol="AAPL"),
            _trade("EX-3", trade_dt="2026-03-10 09:00:00", symbol="MSFT", con_id=2),
        ])
        feb_only = ledger_store.list_trades(
            conn, account_id="U1", from_date="2026-02-01", to_date="2026-02-28",
        )
        assert [r["ib_exec_id"] for r in feb_only] == ["EX-2"]

        msft = ledger_store.list_trades(conn, account_id="U1", symbol="MSFT")
        assert [r["ib_exec_id"] for r in msft] == ["EX-3"]


@pytest.mark.unit
def test_write_pull_result_rolls_back_on_failure(db_path: Path, monkeypatch):
    """If any inner write fails, none of the pull artefacts should land."""
    pull = FlexPullResult(
        run_id="run-1", query_id=1, pulled_at=time.time(),
        period_from="2026-04-24", period_to="2026-04-24",
        xml_path="/tmp/x.xml", xml_sha256="abc",
        trades=[_trade("EX-1")],
        cash_flows=[
            CashFlow(
                account_id="U1", flow_id="U1__F1", currency="EUR",
                amount=100.0, flow_type=CashFlowType.DEPOSIT,
                flow_dt="2026-04-24", source="flex_activity",
                source_run_id="run-1", ingested_at=time.time(),
            ),
        ],
        instruments=[InstrumentInfo(symbol="AAPL", asset_class=AssetClass.STK, con_id=1)],
    )

    # Force insert_corporate_actions to blow up mid-transaction.
    def _boom(*_a, **_k):
        raise RuntimeError("forced failure")
    monkeypatch.setattr(ledger_store, "insert_corporate_actions", _boom)

    with ledger_store.open_db(db_path) as conn:
        with pytest.raises(RuntimeError):
            ledger_store.write_pull_result(conn, pull)
        # Nothing should have landed
        assert ledger_store.list_trades(conn, account_id="U1") == []
        assert conn.execute("SELECT COUNT(*) FROM flex_pulls").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM ledger_cash_flows").fetchone()[0] == 0


@pytest.mark.unit
def test_write_pull_result_persists_all_sections(db_path: Path):
    pull = FlexPullResult(
        run_id="run-2", query_id=2, pulled_at=time.time(),
        period_from="2026-04-24", period_to="2026-04-24",
        xml_path="/tmp/y.xml", xml_sha256="def",
        trades=[_trade("EX-1"), _trade("EX-2")],
        corporate_actions=[
            CorporateAction(
                account_id="U1", con_id=1, symbol="AAPL",
                action_type=CorporateActionType.SPLIT, ex_date="2026-02-01",
                description="4:1 split", source="flex_activity",
                source_run_id="run-2", ingested_at=time.time(),
            ),
        ],
        cash_flows=[
            CashFlow(
                account_id="U1", flow_id="U1__F1", currency="EUR",
                amount=500.0, flow_type=CashFlowType.DEPOSIT,
                flow_dt="2026-03-01", source="flex_activity",
                source_run_id="run-2", ingested_at=time.time(),
            ),
        ],
        fx_rates=[FxRate(date="2026-04-24", currency="USD", base_currency="EUR", rate=0.91)],
        instruments=[InstrumentInfo(symbol="AAPL", asset_class=AssetClass.STK, con_id=1)],
    )

    with ledger_store.open_db(db_path) as conn:
        counts = ledger_store.write_pull_result(conn, pull)
        assert counts["new_trades"] == 2
        assert counts["new_corporate_actions"] == 1
        assert counts["new_cash_flows"] == 1

        # Idempotency: a second write of the same pull should land zero new rows
        # for the append-only tables. ``flex_pulls`` itself is INSERT OR REPLACE
        # by design (latest counts win for the same run_id).
        counts2 = ledger_store.write_pull_result(conn, pull)
        assert counts2["new_trades"] == 0
        assert counts2["new_corporate_actions"] == 0
        assert counts2["new_cash_flows"] == 0


@pytest.mark.unit
def test_replace_positions_snapshot_truncates_per_key(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        rows1 = [{
            "con_id": 1, "symbol": "AAPL", "asset_class": "STK",
            "currency": "USD", "quantity": 10.0,
            "avg_cost_native": 100.0, "avg_cost_base": 90.0,
            "total_cost_basis_base": 900.0, "lots_json": "[]",
        }]
        ledger_store.replace_positions_snapshot(conn, "2026-04-24", "U1", rows1)
        rows2 = [{
            "con_id": 1, "symbol": "AAPL", "asset_class": "STK",
            "currency": "USD", "quantity": 7.0,
            "avg_cost_native": 100.0, "avg_cost_base": 90.0,
            "total_cost_basis_base": 630.0, "lots_json": "[]",
        }]
        ledger_store.replace_positions_snapshot(conn, "2026-04-24", "U1", rows2)
        cur = conn.execute(
            "SELECT quantity FROM positions_snapshot WHERE as_of_date = ? AND account_id = ?",
            ("2026-04-24", "U1"),
        ).fetchall()
        assert len(cur) == 1
        assert cur[0]["quantity"] == 7.0


@pytest.mark.unit
def test_get_instrument_returns_latest_seen_for_symbol(db_path: Path):
    older = InstrumentInfo(symbol="AAPL", asset_class=AssetClass.STK, con_id=1, isin="OLD")
    newer = InstrumentInfo(symbol="AAPL", asset_class=AssetClass.STK, con_id=1, isin="NEW")
    with ledger_store.open_db(db_path) as conn:
        ledger_store.upsert_instruments(conn, [older], now_ts=1.0)
        ledger_store.upsert_instruments(conn, [newer], now_ts=2.0)
        got = ledger_store.get_instrument(conn, symbol="AAPL")
        assert got is not None
        assert got["isin"] == "NEW"
