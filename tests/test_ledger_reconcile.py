"""Tests for FIFO replay + broker-vs-ledger reconciliation.

Covers the contract that gates the M2 cycle context: ledger replay
matches broker positions for clean accounts, drifts surface as BLOCKER
rows on mismatch, cash residuals fall under tolerance, and
report-date filtering keeps Activity-Flex breakout-by-day pulls from
double-counting positions.
"""
from __future__ import annotations

import time
from pathlib import Path

import pytest

from tradingagents.dataflows.ibkr.models import (
    AssetClass,
    BuySell,
    OpenClose,
    Position,
    TradeRow,
)
from tradingagents.storage import ledger_store, positions, reconcile


def _trade(ib_exec_id: str, *, qty: float, price: float,
           account_id: str = "U1", con_id: int = 1, symbol: str = "AAPL",
           commission: float = -1.0, fx: float = 1.0,
           trade_dt: str = "2026-01-15 10:00:00") -> TradeRow:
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
        proceeds=-qty * price - commission,
        ib_commission=commission,
        fx_rate_to_base=fx,
        trade_dt=trade_dt,
        buy_sell=BuySell.BUY if qty >= 0 else BuySell.SELL,
        source="flex_tcf",
        source_run_id="run-1",
        ingested_at=time.time(),
        open_close=OpenClose.OPEN if qty >= 0 else OpenClose.CLOSE,
    )


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "ledger.db"


@pytest.mark.unit
def test_replay_two_buys_yields_summed_quantity_and_avg_cost(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [
            _trade("EX-1", qty=10, price=100.0, fx=0.9, trade_dt="2026-01-10 10:00:00"),
            _trade("EX-2", qty=5,  price=110.0, fx=0.95, trade_dt="2026-01-15 10:00:00"),
        ])
        positions.build_snapshot(conn, account_id="U1", as_of_date="2026-04-24")
        rows = conn.execute(
            "SELECT quantity, avg_cost_native FROM positions_snapshot WHERE account_id=? AND con_id=?",
            ("U1", 1),
        ).fetchall()
        assert len(rows) == 1
        assert rows[0]["quantity"] == pytest.approx(15.0)
        # Native avg cost ≈ (10*100 + 1 + 5*110 + 1) / 15
        assert rows[0]["avg_cost_native"] == pytest.approx((1001 + 551) / 15, rel=1e-6)


@pytest.mark.unit
def test_replay_fifo_sell_consumes_oldest_lot_first(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [
            _trade("EX-1", qty=10, price=100.0, trade_dt="2026-01-10 10:00:00"),
            _trade("EX-2", qty=10, price=200.0, trade_dt="2026-02-10 10:00:00"),
            _trade("EX-3", qty=-5, price=250.0, trade_dt="2026-03-10 10:00:00"),
        ])
        positions.build_snapshot(conn, account_id="U1", as_of_date="2026-04-24")
        row = conn.execute(
            "SELECT quantity, lots_json FROM positions_snapshot WHERE account_id=? AND con_id=?",
            ("U1", 1),
        ).fetchone()
        assert row["quantity"] == pytest.approx(15.0)
        # The first lot (5 remaining @ 100) should be at the head of lots_json
        import json
        lots = json.loads(row["lots_json"])
        assert lots[0]["price_native"] == 100.0
        assert lots[0]["qty_remaining"] == pytest.approx(5.0)
        assert lots[1]["price_native"] == 200.0
        assert lots[1]["qty_remaining"] == pytest.approx(10.0)


@pytest.mark.unit
def test_replay_close_to_zero_position_is_omitted_from_snapshot(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [
            _trade("EX-1", qty=10, price=100.0, trade_dt="2026-01-10 10:00:00"),
            _trade("EX-2", qty=-10, price=110.0, trade_dt="2026-02-10 10:00:00"),
        ])
        positions.build_snapshot(conn, account_id="U1", as_of_date="2026-04-24")
        n = conn.execute(
            "SELECT COUNT(*) FROM positions_snapshot WHERE account_id=? AND con_id=?",
            ("U1", 1),
        ).fetchone()[0]
        assert n == 0


@pytest.mark.unit
def test_replay_ignores_trades_after_as_of_date(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [
            _trade("EX-1", qty=10, price=100.0, trade_dt="2026-01-10 10:00:00"),
            _trade("EX-2", qty=5,  price=200.0, trade_dt="2026-04-25 10:00:00"),
        ])
        positions.build_snapshot(conn, account_id="U1", as_of_date="2026-04-24")
        row = conn.execute(
            "SELECT quantity FROM positions_snapshot WHERE account_id=? AND con_id=?",
            ("U1", 1),
        ).fetchone()
        assert row["quantity"] == pytest.approx(10.0)


@pytest.mark.unit
def test_reconcile_clean_account_has_zero_blockers(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [
            _trade("EX-1", qty=10, price=100.0, trade_dt="2026-01-10 10:00:00"),
        ])
        positions.build_snapshot(conn, account_id="U1", as_of_date="2026-04-24")
        broker = [Position(
            account_id="U1", con_id=1, symbol="AAPL", asset_class=AssetClass.STK,
            currency="USD", quantity=10.0, report_date="2026-04-24",
        )]
        summary = reconcile.reconcile_positions(
            conn, account_id="U1", as_of_date="2026-04-24", broker_positions=broker,
        )
        assert summary["blocker_count"] == 0
        assert summary["ok_count"] == 1


@pytest.mark.unit
def test_reconcile_quantity_drift_raises_blocker(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [
            _trade("EX-1", qty=10, price=100.0, trade_dt="2026-01-10 10:00:00"),
        ])
        positions.build_snapshot(conn, account_id="U1", as_of_date="2026-04-24")
        # Broker says 9 — ledger has 10. One-share drift = BLOCKER.
        broker = [Position(
            account_id="U1", con_id=1, symbol="AAPL", asset_class=AssetClass.STK,
            currency="USD", quantity=9.0, report_date="2026-04-24",
        )]
        summary = reconcile.reconcile_positions(
            conn, account_id="U1", as_of_date="2026-04-24", broker_positions=broker,
        )
        assert summary["blocker_count"] == 1
        diff = summary["diff_rows"][0]
        assert diff["severity"] == "BLOCKER"
        assert diff["delta"] == pytest.approx(1.0)
        assert diff["symbol"] == "AAPL"


@pytest.mark.unit
def test_reconcile_cash_subcent_residual_within_tolerance_is_ok(db_path: Path):
    """Sub-cent cash residual (< 0.01) sits inside CASH tolerance → OK, not logged."""
    with ledger_store.open_db(db_path) as conn:
        broker = [Position(
            account_id="U1", con_id=999, symbol="USD", asset_class=AssetClass.CASH,
            currency="USD", quantity=0.005, report_date="2026-04-24",
        )]
        summary = reconcile.reconcile_positions(
            conn, account_id="U1", as_of_date="2026-04-24", broker_positions=broker,
        )
        assert summary["blocker_count"] == 0
        assert summary["info_count"] == 0
        assert summary["ok_count"] == 1


@pytest.mark.unit
def test_reconcile_cash_drift_beyond_tolerance_is_info_not_blocker(db_path: Path):
    """Larger cash drift still classifies as INFO (not BLOCKER) — cost-basis-style noise."""
    with ledger_store.open_db(db_path) as conn:
        broker = [Position(
            account_id="U1", con_id=999, symbol="USD", asset_class=AssetClass.CASH,
            currency="USD", quantity=5.0, report_date="2026-04-24",
        )]
        summary = reconcile.reconcile_positions(
            conn, account_id="U1", as_of_date="2026-04-24", broker_positions=broker,
        )
        assert summary["blocker_count"] == 0
        assert summary["info_count"] == 1


@pytest.mark.unit
def test_reconcile_filters_broker_positions_by_report_date(db_path: Path):
    """Activity-Flex breakout-by-day emits one OpenPosition per business day;
    reconciler must filter to the requested as_of_date or it double-counts."""
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [
            _trade("EX-1", qty=10, price=100.0, trade_dt="2026-01-10 10:00:00"),
        ])
        positions.build_snapshot(conn, account_id="U1", as_of_date="2026-04-24")
        broker = [
            # Yesterday's row — must be ignored
            Position(account_id="U1", con_id=1, symbol="AAPL",
                     asset_class=AssetClass.STK, currency="USD",
                     quantity=999.0, report_date="2026-04-23"),
            # Today — the row that should drive reconciliation
            Position(account_id="U1", con_id=1, symbol="AAPL",
                     asset_class=AssetClass.STK, currency="USD",
                     quantity=10.0, report_date="2026-04-24"),
        ]
        summary = reconcile.reconcile_positions(
            conn, account_id="U1", as_of_date="2026-04-24", broker_positions=broker,
        )
        assert summary["blocker_count"] == 0
        assert summary["ok_count"] == 1


@pytest.mark.unit
def test_reconcile_skips_other_accounts(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [
            _trade("EX-1", qty=10, price=100.0, trade_dt="2026-01-10 10:00:00"),
        ])
        positions.build_snapshot(conn, account_id="U1", as_of_date="2026-04-24")
        broker = [Position(
            account_id="U999", con_id=1, symbol="AAPL", asset_class=AssetClass.STK,
            currency="USD", quantity=10.0, report_date="2026-04-24",
        )]
        # The U999 row is filtered out → broker map empty → ledger qty 10 stands alone.
        summary = reconcile.reconcile_positions(
            conn, account_id="U1", as_of_date="2026-04-24", broker_positions=broker,
        )
        # Ledger has 10 and broker map empty = 10 vs 0 BLOCKER drift.
        assert summary["blocker_count"] == 1
        assert "missing from broker report" in (summary["diff_rows"][0]["notes"] or "")
