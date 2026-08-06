"""Derive ``positions_snapshot`` from the append-only trade ledger.

FIFO lot tracking. Replays trades in chronological order per ``(account_id,
con_id)`` and maintains an open-lot queue:

- BUY (or any opening trade with positive quantity) appends a new lot.
- SELL (or any closing trade with negative quantity) consumes lots from the
  front of the queue, accruing realized P/L.
- Cost basis stays in native currency *and* base currency. ``fx_rate_to_base``
  is captured at trade time and never re-applied — so cost basis in base
  currency does not drift if FX moves.

Cost basis convention: lot-cost = ``trade_price * quantity + ib_commission``.
This matches the IBKR Activity Statement's "Basis" field (commission is rolled
into cost). Realized P/L on a SELL = ``proceeds - lot_cost_consumed``, where
``proceeds = -trade_price * quantity_signed - ib_commission`` (commission is
deducted from proceeds in IBKR's convention).
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date as date_cls, datetime

from tradingagents.storage import ledger_store


@dataclass
class _Lot:
    """One open FIFO lot, in native currency."""
    qty_remaining: float
    price_native: float
    fx_rate_to_base: float
    commission_native: float  # commission attributed to the lot, prorated
    trade_dt: str
    lot_id: str | None = None

    def cost_native(self) -> float:
        return self.qty_remaining * self.price_native + self.commission_native

    def cost_base(self) -> float:
        return self.cost_native() * self.fx_rate_to_base


@dataclass
class _PositionState:
    con_id: int
    symbol: str
    asset_class: str
    currency: str
    listing_exchange: str | None = None
    isin: str | None = None
    lots: list[_Lot] = field(default_factory=list)
    realized_pnl_base: float = 0.0
    realized_pnl_ytd_base: float = 0.0
    last_trade_dt: str = ""

    def total_quantity(self) -> float:
        return sum(l.qty_remaining for l in self.lots)  # noqa: E741  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md

    def total_cost_basis_base(self) -> float:
        return sum(l.cost_base() for l in self.lots)  # noqa: E741  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md

    def total_cost_basis_native(self) -> float:
        return sum(l.cost_native() for l in self.lots)  # noqa: E741  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md

    def avg_cost_native(self) -> float:
        qty = self.total_quantity()
        if qty == 0:
            return 0.0
        return self.total_cost_basis_native() / qty

    def avg_cost_base(self) -> float:
        qty = self.total_quantity()
        if qty == 0:
            return 0.0
        return self.total_cost_basis_base() / qty

    def lots_json(self) -> str:
        return json.dumps(
            [
                {
                    "qty_remaining": l.qty_remaining,
                    "price_native": l.price_native,
                    "fx_rate_to_base": l.fx_rate_to_base,
                    "commission_native": l.commission_native,
                    "trade_dt": l.trade_dt,
                    "lot_id": l.lot_id,
                }
                for l in self.lots  # noqa: E741  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            ]
        )


def _ytd_cutoff(as_of_date: str) -> str:
    """Jan 1 of the year of ``as_of_date``, as YYYY-MM-DD."""
    try:
        d = datetime.strptime(as_of_date, "%Y-%m-%d").date()
    except ValueError:
        d = date_cls.today()
    return f"{d.year}-01-01"


def _consume_fifo(state: _PositionState, sell_qty: float, sell_price: float, sell_commission: float, fx: float, ytd_cutoff: str, trade_dt: str) -> None:
    """Apply a SELL of ``sell_qty`` (positive magnitude) against state's lots."""
    proceeds_native = sell_qty * sell_price - sell_commission  # IBKR: commission reduces proceeds
    proceeds_base = proceeds_native * fx
    qty_to_close = sell_qty
    consumed_cost_base = 0.0
    while qty_to_close > 1e-12 and state.lots:
        lot = state.lots[0]
        take = min(lot.qty_remaining, qty_to_close)
        # Prorate this lot's commission to the take fraction
        if lot.qty_remaining > 0:  # noqa: SIM108  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            take_frac = take / lot.qty_remaining
        else:
            take_frac = 0.0
        cost_native_taken = take * lot.price_native + lot.commission_native * take_frac
        cost_base_taken = cost_native_taken * lot.fx_rate_to_base
        consumed_cost_base += cost_base_taken
        # Reduce the lot
        lot.qty_remaining -= take
        lot.commission_native -= lot.commission_native * take_frac
        if lot.qty_remaining <= 1e-9:
            state.lots.pop(0)
        qty_to_close -= take

    realized = proceeds_base - consumed_cost_base
    state.realized_pnl_base += realized
    if trade_dt and trade_dt[:10] >= ytd_cutoff:
        state.realized_pnl_ytd_base += realized


def replay_ledger(
    trades: Iterable[dict],
    *,
    as_of_date: str,
) -> dict[tuple[str, int], _PositionState]:
    """Replay trades up to and including ``as_of_date`` (YYYY-MM-DD).

    ``trades`` rows are expected in the shape returned by
    ``ledger_store.list_trades`` (sqlite3 Row converted to dict).
    """
    cutoff = as_of_date
    ytd = _ytd_cutoff(as_of_date)
    states: dict[tuple[str, int], _PositionState] = {}

    # Sort defensively; list_trades already orders by trade_dt asc.
    sorted_trades = sorted(trades, key=lambda r: (r.get("trade_dt") or "", r.get("ib_exec_id") or ""))

    for t in sorted_trades:
        trade_date_only = (t.get("trade_dt") or "")[:10]
        if trade_date_only and trade_date_only > cutoff:
            continue
        key = (t["account_id"], int(t["con_id"]))
        state = states.get(key)
        if state is None:
            state = _PositionState(
                con_id=int(t["con_id"]),
                symbol=t["symbol"],
                asset_class=t["asset_class"],
                currency=t["currency"],
                listing_exchange=t.get("listing_exchange"),
                isin=t.get("isin"),
            )
            states[key] = state

        # Refresh display attributes (latest trade wins)
        state.symbol = t["symbol"]
        state.listing_exchange = t.get("listing_exchange") or state.listing_exchange
        state.isin = t.get("isin") or state.isin
        state.asset_class = t["asset_class"]
        state.currency = t["currency"]
        state.last_trade_dt = t.get("trade_dt") or state.last_trade_dt

        qty = float(t["quantity_signed"])
        price = float(t["trade_price"])
        commission = abs(float(t["ib_commission"]))
        fx = float(t["fx_rate_to_base"])

        if qty > 0:
            # Opening (buy or short cover not handled here — assumes long-only)
            state.lots.append(
                _Lot(
                    qty_remaining=qty,
                    price_native=price,
                    fx_rate_to_base=fx,
                    commission_native=commission,
                    trade_dt=t.get("trade_dt") or "",
                    lot_id=t.get("lot_id"),
                )
            )
        elif qty < 0:
            sell_qty = abs(qty)
            _consume_fifo(
                state,
                sell_qty=sell_qty,
                sell_price=price,
                sell_commission=commission,
                fx=fx,
                ytd_cutoff=ytd,
                trade_dt=t.get("trade_dt") or "",
            )

    return states


def build_snapshot(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    as_of_date: str,
) -> int:
    """Replay ledger into ``positions_snapshot`` for one (account, as_of_date).

    Returns the number of position rows written. Existing rows for that key
    are deleted first; this is the materialized-view contract.
    """
    rows = ledger_store.list_trades(conn, account_id=account_id, to_date=as_of_date + " 23:59:59")
    states = replay_ledger(rows, as_of_date=as_of_date)
    payload = []
    for (acc, con_id), s in states.items():  # noqa: B007  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
        if abs(s.total_quantity()) < 1e-9:
            continue
        payload.append(
            {
                "con_id": con_id,
                "symbol": s.symbol,
                "isin": s.isin,
                "asset_class": s.asset_class,
                "listing_exchange": s.listing_exchange,
                "currency": s.currency,
                "quantity": s.total_quantity(),
                "avg_cost_native": s.avg_cost_native(),
                "avg_cost_base": s.avg_cost_base(),
                "total_cost_basis_base": s.total_cost_basis_base(),
                "realized_pnl_ytd_base": s.realized_pnl_ytd_base,
                "lots_json": s.lots_json(),
            }
        )
    return ledger_store.replace_positions_snapshot(conn, as_of_date, account_id, payload)
