"""Tests for closed-position reconstruction (task-26, cockpit-ux-repair).

Covers the documented FIFO management-view reconstruction in
:mod:`tradingagents.cycle.closed_positions`:

- a clean buy -> full sell yields ONE closed position with FIFO realized P&L
  net of ALL fees (ib_commission + taxes + other_fees), base-converted;
- a PARTIAL exit yields NO closed position but the correct partial realized
  amount on the still-open episode, and proves FIFO (oldest lot consumed first);
- buy -> full exit -> buy -> full exit yields TWO distinct episodes, not merged;
- NULL open_close/lot_id still resolves via trade_dt FIFO (input given out of
  order to prove the flag is not trusted);
- a 2:1 split (and reverse split) is NOT misread as a trade;
- unmatched sells are counted + reported, never dropped, never crash;
- the matching rule + management-view disclaimer are on the returned data;
- the "since exit" enrichment uses an INJECTED price fetch (no live network),
  mirroring the fetch_price_history mocking pattern used elsewhere;
- reconstruct_from_ledger is READ-ONLY (ledger_trades is byte-for-byte
  unchanged after a run).

No live network and no live yfinance: the price fetch is always injected.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from tradingagents.cycle import closed_positions as cp
from tradingagents.dataflows.ibkr.models import (
    AssetClass,
    BuySell,
    CorporateAction,
    CorporateActionType,
    OpenClose,
    TradeRow,
)
from tradingagents.storage import ledger_store


# ─────────────────────────────── builders ────────────────────────────────────


def _trade(
    ib_exec_id: str,
    *,
    qty: float,
    price: float,
    dt: str,
    account_id: str = "U1",
    con_id: int = 1,
    symbol: str = "AAPL",
    isin: str | None = "US0378331005",
    listing_exchange: str | None = "NASDAQ",
    asset_class: str = "STK",
    currency: str = "USD",
    base_currency: str = "EUR",
    commission: float = 0.0,
    taxes: float = 0.0,
    other_fees: float = 0.0,
    fx: float = 1.0,
    open_close: str | None = "O",
    lot_id: str | None = None,
) -> dict:
    """A dict in the exact shape ``ledger_store.list_trades`` returns."""
    return {
        "trade_id": f"{account_id}__{ib_exec_id}",
        "ib_exec_id": ib_exec_id,
        "account_id": account_id,
        "con_id": con_id,
        "symbol": symbol,
        "isin": isin,
        "asset_class": asset_class,
        "listing_exchange": listing_exchange,
        "currency": currency,
        "base_currency": base_currency,
        "quantity_signed": qty,
        "trade_price": price,
        "proceeds": -qty * price,
        "ib_commission": commission,
        "taxes": taxes,
        "other_fees": other_fees,
        "fx_rate_to_base": fx,
        "trade_dt": dt,
        "open_close": open_close,
        "lot_id": lot_id,
        "buy_sell": "BUY" if qty >= 0 else "SELL",
    }


def _ca(
    *,
    ex_date: str,
    account_id: str = "U1",
    con_id: int = 1,
    symbol: str = "AAPL",
    isin: str | None = "US0378331005",
    action_type: str = "SPLIT",
    ratio: float | None = None,
    quantity_delta: float | None = None,
    cash_delta: float | None = None,
) -> dict:
    return {
        "account_id": account_id,
        "con_id": con_id,
        "symbol": symbol,
        "isin": isin,
        "action_type": action_type,
        "ex_date": ex_date,
        "ratio": ratio,
        "quantity_delta": quantity_delta,
        "cash_delta": cash_delta,
    }


# ───────────────────────────── clean round-trip ──────────────────────────────


@pytest.mark.unit
def test_clean_buy_sell_is_one_closed_position_fifo_net_of_all_fees():
    """buy 10@100 -> sell 10@110 with commission + taxes + other_fees, fx 0.9."""
    trades = [
        _trade("B1", qty=10, price=100.0, dt="2026-01-05 10:00:00",
               commission=-1.0, taxes=0.0, other_fees=0.0, fx=0.9),
        _trade("S1", qty=-10, price=110.0, dt="2026-03-05 15:30:00",
               commission=-1.0, taxes=-0.5, other_fees=-0.2, fx=0.9),
    ]

    result = cp.reconstruct_closed_positions(trades)

    assert len(result.closed_positions) == 1
    assert result.open_episodes == []
    assert result.unmatched_count == 0

    pos = result.closed_positions[0]
    assert pos.matching_rule == "FIFO"
    assert pos.view == "management"
    assert pos.episode_index == 1
    assert pos.quantity == pytest.approx(10.0)
    assert pos.entry_date == "2026-01-05"
    assert pos.exit_date == "2026-03-05"
    assert pos.entry_avg_price_native == pytest.approx(100.0)
    assert pos.exit_avg_price_native == pytest.approx(110.0)
    assert pos.entry_avg_price_base == pytest.approx(90.0)   # 100 * 0.9
    assert pos.exit_avg_price_base == pytest.approx(99.0)    # 110 * 0.9
    # cost basis = (10*100 + 1) * 0.9 ; proceeds = (10*110 - 1.7) * 0.9
    assert pos.cost_basis_base == pytest.approx(900.9)
    assert pos.proceeds_base == pytest.approx(988.47)
    assert pos.fees_base == pytest.approx(2.43)             # (1 + 1.7) * 0.9
    assert pos.realized_pnl_base == pytest.approx(87.57)    # 988.47 - 900.9
    assert pos.holding_period_days == 59                    # 2026 not a leap year


# ─────────────────────────────── partial exit ────────────────────────────────


@pytest.mark.unit
def test_partial_exit_emits_no_closed_position_and_tracks_fifo_partial_realized():
    """Two lots at different prices; selling one lot's worth must consume the
    OLDEST lot (FIFO), accrue partial realized, and emit NO closed record."""
    trades = [
        _trade("B1", qty=10, price=10.0, dt="2026-01-01 10:00:00", commission=-1.0),
        _trade("B2", qty=10, price=20.0, dt="2026-01-02 10:00:00", commission=-1.0),
        _trade("S1", qty=-10, price=30.0, dt="2026-02-01 10:00:00", commission=-1.0),
    ]

    result = cp.reconstruct_closed_positions(trades)

    assert result.closed_positions == []            # partial exit -> nothing closed
    assert result.unmatched_count == 0
    assert len(result.open_episodes) == 1

    ep = result.open_episodes[0]
    assert ep.quantity_open == pytest.approx(10.0)
    assert ep.episode_index == 1
    # FIFO consumes the 10@10 lot (with its $1 fee), not the 10@20 lot:
    #   proceeds (10*30 - 1) - cost (10*10 + 1) = 299 - 101 = 198
    # LIFO would give 299 - 201 = 98, so this pins FIFO.
    assert ep.realized_pnl_base == pytest.approx(198.0)


# ──────────────────────── re-entry -> two episodes ────────────────────────────


@pytest.mark.unit
def test_reentry_after_full_exit_yields_two_distinct_episodes():
    trades = [
        _trade("B1", qty=10, price=10.0, dt="2026-01-01 10:00:00"),
        _trade("S1", qty=-10, price=12.0, dt="2026-02-01 10:00:00"),
        _trade("B2", qty=5, price=20.0, dt="2026-03-01 10:00:00"),
        _trade("S2", qty=-5, price=25.0, dt="2026-04-01 10:00:00"),
    ]

    result = cp.reconstruct_closed_positions(trades)

    assert len(result.closed_positions) == 2
    assert result.open_episodes == []
    assert result.unmatched_count == 0

    first, second = result.closed_positions
    assert first.episode_index == 1
    assert first.quantity == pytest.approx(10.0)
    assert first.entry_date == "2026-01-01"
    assert first.exit_date == "2026-02-01"
    assert first.realized_pnl_base == pytest.approx(20.0)   # 10*12 - 10*10

    assert second.episode_index == 2
    assert second.quantity == pytest.approx(5.0)
    assert second.entry_date == "2026-03-01"
    assert second.exit_date == "2026-04-01"
    assert second.realized_pnl_base == pytest.approx(25.0)  # 5*25 - 5*20


# ─────────────────── NULL open_close / lot_id -> FIFO by date ─────────────────


@pytest.mark.unit
def test_null_open_close_and_lot_id_resolves_via_trade_dt_fifo():
    """Flags absent AND input given out of chronological order: matching must
    fall back to trade_dt FIFO and not trust the missing flag."""
    trades = [
        # SELL listed first in the input, but dated AFTER the buy.
        _trade("S1", qty=-10, price=30.0, dt="2026-02-01 10:00:00",
               open_close=None, lot_id=None),
        _trade("B1", qty=10, price=10.0, dt="2026-01-01 10:00:00",
               open_close=None, lot_id=None),
    ]

    result = cp.reconstruct_closed_positions(trades)

    assert result.unmatched_count == 0                  # NOT misread as an oversell
    assert len(result.closed_positions) == 1
    pos = result.closed_positions[0]
    assert pos.entry_date == "2026-01-01"
    assert pos.exit_date == "2026-02-01"
    assert pos.quantity == pytest.approx(10.0)
    assert pos.realized_pnl_base == pytest.approx(200.0)   # 10*30 - 10*10


# ─────────────────────────── corporate actions ───────────────────────────────


@pytest.mark.unit
def test_two_for_one_split_via_quantity_delta_not_misread_as_trade():
    """buy 100@10, 2:1 split (+100 delta), sell 200@6 -> one clean round-trip."""
    trades = [
        _trade("B1", qty=100, price=10.0, dt="2026-01-01 10:00:00"),
        _trade("S1", qty=-200, price=6.0, dt="2026-03-01 10:00:00"),
    ]
    cas = [_ca(ex_date="2026-02-01", quantity_delta=100.0)]

    result = cp.reconstruct_closed_positions(trades, cas)

    assert result.unmatched_count == 0          # split let the 200 sell match cleanly
    assert result.open_episodes == []
    assert len(result.closed_positions) == 1
    pos = result.closed_positions[0]
    assert pos.quantity == pytest.approx(200.0)             # post-split
    assert pos.entry_avg_price_native == pytest.approx(5.0)  # 1000 / 200
    assert pos.exit_avg_price_native == pytest.approx(6.0)
    assert pos.cost_basis_base == pytest.approx(1000.0)
    assert pos.proceeds_base == pytest.approx(1200.0)
    assert pos.realized_pnl_base == pytest.approx(200.0)


@pytest.mark.unit
def test_two_for_one_split_via_ratio_field():
    trades = [
        _trade("B1", qty=100, price=10.0, dt="2026-01-01 10:00:00"),
        _trade("S1", qty=-200, price=6.0, dt="2026-03-01 10:00:00"),
    ]
    cas = [_ca(ex_date="2026-02-01", ratio=2.0)]

    result = cp.reconstruct_closed_positions(trades, cas)

    assert result.unmatched_count == 0
    assert len(result.closed_positions) == 1
    assert result.closed_positions[0].quantity == pytest.approx(200.0)
    assert result.closed_positions[0].realized_pnl_base == pytest.approx(200.0)


@pytest.mark.unit
def test_one_for_two_reverse_split_scales_lots_down():
    """reverse split 100 -> 50 (delta -50); sell 50@25 closes it cleanly."""
    trades = [
        _trade("B1", qty=100, price=10.0, dt="2026-01-01 10:00:00"),
        _trade("S1", qty=-50, price=25.0, dt="2026-03-01 10:00:00"),
    ]
    cas = [_ca(ex_date="2026-02-01", quantity_delta=-50.0)]

    result = cp.reconstruct_closed_positions(trades, cas)

    assert result.unmatched_count == 0
    assert len(result.closed_positions) == 1
    pos = result.closed_positions[0]
    assert pos.quantity == pytest.approx(50.0)
    assert pos.entry_avg_price_native == pytest.approx(20.0)   # 1000 / 50
    assert pos.realized_pnl_base == pytest.approx(250.0)       # 50*25 - 50*20


# ───────────────────────────── unmatched trades ──────────────────────────────


@pytest.mark.unit
def test_sell_without_prior_buy_is_counted_not_dropped_or_crashed():
    trades = [_trade("S1", qty=-10, price=30.0, dt="2026-01-01 10:00:00")]

    result = cp.reconstruct_closed_positions(trades)   # must not raise

    assert result.closed_positions == []
    assert result.open_episodes == []
    assert result.unmatched_count == 1
    um = result.unmatched_trades[0]
    assert um.quantity_unmatched == pytest.approx(10.0)
    assert um.reason == "sell_without_prior_buy"
    assert um.trade_ref == "S1"
    assert um.symbol == "AAPL"


@pytest.mark.unit
def test_oversell_matches_available_and_reports_residual():
    """buy 5, sell 10 -> a 5-share closed position PLUS a 5-share unmatched residual."""
    trades = [
        _trade("B1", qty=5, price=10.0, dt="2026-01-01 10:00:00"),
        _trade("S1", qty=-10, price=30.0, dt="2026-02-01 10:00:00"),
    ]

    result = cp.reconstruct_closed_positions(trades)

    assert len(result.closed_positions) == 1
    pos = result.closed_positions[0]
    assert pos.quantity == pytest.approx(5.0)
    assert pos.realized_pnl_base == pytest.approx(100.0)   # 5*30 - 5*10

    assert result.unmatched_count == 1
    um = result.unmatched_trades[0]
    assert um.quantity_unmatched == pytest.approx(5.0)
    assert um.reason == "oversell_residual"


# ──────────────────────── documented rule / disclaimer ────────────────────────


@pytest.mark.unit
def test_matching_rule_and_management_view_are_documented_in_output():
    trades = [
        _trade("B1", qty=1, price=10.0, dt="2026-01-01 10:00:00"),
        _trade("S1", qty=-1, price=12.0, dt="2026-02-01 10:00:00"),
    ]

    result = cp.reconstruct_closed_positions(trades)

    assert result.matching_rule == "FIFO"
    assert result.view == "management"
    assert result.closed_positions[0].matching_rule == "FIFO"
    assert result.closed_positions[0].view == "management"

    d = result.to_dict()
    assert d["matching_rule"] == "FIFO"
    assert d["view"] == "management"
    assert d["unmatched_count"] == 0
    assert d["closed_positions"][0]["matching_rule"] == "FIFO"
    assert d["closed_positions"][0]["view"] == "management"


# ───────────────────── "how's it doing since you sold" ────────────────────────


@pytest.mark.unit
def test_since_exit_enrichment_uses_injected_price_fetch_no_network():
    trades = [
        _trade("B1", qty=10, price=100.0, dt="2026-01-05 10:00:00"),
        _trade("S1", qty=-10, price=110.0, dt="2026-03-05 10:00:00"),
    ]
    result = cp.reconstruct_closed_positions(trades)

    calls: list[tuple] = []

    def fake_fetch(analyst_ticker, from_date, isin):
        calls.append((analyst_ticker, from_date, isin))
        return [{"date": "2026-06-01", "close": 150.0}]

    def fake_mapper(symbol, listing_exchange):
        return f"{symbol}.MAPPED", False

    cp.enrich_since_exit(result, price_fetcher=fake_fetch, ticker_mapper=fake_mapper)

    # Fetch was asked for the mapped ticker, FROM the exit date, with the isin.
    assert calls == [("AAPL.MAPPED", "2026-03-05", "US0378331005")]
    se = result.closed_positions[0].since_exit
    assert se is not None
    assert se["analyst_ticker"] == "AAPL.MAPPED"
    assert se["as_of"] == "2026-06-01"
    assert se["exit_price"] == pytest.approx(110.0)
    assert se["current_price"] == pytest.approx(150.0)
    assert se["pct_change"] == pytest.approx((150.0 - 110.0) / 110.0 * 100.0)


@pytest.mark.unit
def test_since_exit_enrichment_is_web_safe_on_fetch_failure():
    trades = [
        _trade("B1", qty=10, price=100.0, dt="2026-01-05 10:00:00"),
        _trade("S1", qty=-10, price=110.0, dt="2026-03-05 10:00:00"),
    ]
    result = cp.reconstruct_closed_positions(trades)

    def boom_fetch(analyst_ticker, from_date, isin):
        raise RuntimeError("network down")

    # Must not raise; since_exit stays None.
    cp.enrich_since_exit(
        result, price_fetcher=boom_fetch, ticker_mapper=lambda s, e: (s, False)
    )
    assert result.closed_positions[0].since_exit is None


@pytest.mark.unit
def test_since_exit_empty_series_leaves_since_exit_none():
    trades = [
        _trade("B1", qty=10, price=100.0, dt="2026-01-05 10:00:00"),
        _trade("S1", qty=-10, price=110.0, dt="2026-03-05 10:00:00"),
    ]
    result = cp.reconstruct_closed_positions(trades)
    cp.enrich_since_exit(
        result, price_fetcher=lambda t, f, i: [], ticker_mapper=lambda s, e: (s, False)
    )
    assert result.closed_positions[0].since_exit is None


# ─────────────────── DB reader is read-only (no mutation) ─────────────────────


def _trade_row(ib_exec_id: str, *, qty: float, price: float, dt: str,
               commission: float = -1.0, con_id: int = 1) -> TradeRow:
    return TradeRow(
        account_id="U1",
        ib_exec_id=ib_exec_id,
        con_id=con_id,
        symbol="AAPL",
        asset_class=AssetClass.STK,
        currency="USD",
        base_currency="EUR",
        quantity_signed=qty,
        trade_price=price,
        proceeds=-qty * price,
        ib_commission=commission,
        fx_rate_to_base=1.0,
        trade_dt=dt,
        buy_sell=BuySell.BUY if qty >= 0 else BuySell.SELL,
        source="flex_tcf",
        source_run_id="run-1",
        ingested_at=time.time(),
        open_close=OpenClose.OPEN,
    )


@pytest.mark.unit
def test_reconstruct_from_ledger_is_read_only(tmp_path: Path):
    db_path = tmp_path / "ledger.db"
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [
            _trade_row("B1", qty=10, price=10.0, dt="2026-01-01 10:00:00"),
            _trade_row("S1", qty=-10, price=12.0, dt="2026-02-01 10:00:00"),
        ])
        ledger_store.insert_corporate_actions(conn, [
            CorporateAction(
                account_id="U1", con_id=1, symbol="AAPL",
                action_type=CorporateActionType.SPLIT, ex_date="2026-01-15",
                description="informational", source="flex_activity",
                source_run_id="run-1", ingested_at=time.time(),
                ratio=None, quantity_delta=None,   # no usable factor -> skipped
            ),
        ])

        before = conn.execute(
            "SELECT * FROM ledger_trades ORDER BY trade_id"
        ).fetchall()

        result = cp.reconstruct_from_ledger(conn, account_id="U1")

        after = conn.execute(
            "SELECT * FROM ledger_trades ORDER BY trade_id"
        ).fetchall()

    # ledger_trades is byte-for-byte unchanged (no insert/update/delete).
    assert [tuple(r) for r in before] == [tuple(r) for r in after]
    assert len(before) == 2

    assert len(result.closed_positions) == 1
    pos = result.closed_positions[0]
    assert pos.quantity == pytest.approx(10.0)
    # realized = (10*12 - 1) - (10*10 + 1) = 119 - 101 = 18   (commission -1 each side)
    assert pos.realized_pnl_base == pytest.approx(18.0)
    assert result.unmatched_count == 0
