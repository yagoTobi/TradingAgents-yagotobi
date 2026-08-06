"""CycleContext: ephemeral per-process bundle of broker truth + memory + prices.

Key invariants:
  - Pure dataclass — no __hash__, no persistence methods (CYCL-10)
  - reconciled=False does not raise (CYCL-08)
  - reconciled excludes funds and SQ-0 residuals (D-03, D-05)
  - cash_by_ccy comes from IBKR's authoritative <CashReport> snapshot
    (cash_report_snapshot table); it falls back to the legacy ledger_cash_flows
    reconstruction only when no snapshot exists, and carries a cash_degraded flag
    when a base total cannot be fully resolved
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Optional

import pandas as pd

from tradingagents.agents.utils.memory import TradingMemoryLog
from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.storage import ledger_store

if TYPE_CHECKING:
    from tradingagents.cycle.prices import PriceCache  # plan 02-02

logger = logging.getLogger(__name__)


@dataclass
class PortfolioContext:
    """Open positions + cash as of as_of_date.

    ``cash_by_ccy`` / ``cash_total_base`` come from IBKR's OWN authoritative
    ``<CashReport>`` ending-cash snapshot (``cash_report_snapshot`` table) via
    :func:`tradingagents.cycle.cash.cash_from_report_snapshot`. When no snapshot
    exists yet for the account, they fall back to the legacy non-trade
    ``ledger_cash_flows`` reconstruction (a known lower bound). The ``cash_*``
    fields mirror the top-level ``reconciled`` flag pattern: a sibling
    data-quality signal that never raises.
    """
    as_of_date: str
    account_id: str
    positions: list[dict] = field(default_factory=list)
    # Native per-currency totals are FX-independent (always complete); the base
    # roll-up may be a lower bound when cash_degraded is True.
    cash_by_ccy: dict[str, float] = field(default_factory=dict)
    cash_base_currency: Optional[str] = None
    cash_total_base: float = 0.0
    cash_degraded: bool = False
    cash_degraded_currencies: tuple[str, ...] = ()

    def nav_eur(self, prices: "PriceCache") -> float:
        """Sum total_cost_basis_base across positions as M2 NAV proxy.

        M2 ships cost-basis NAV (mirrors cli/ledger.py:show_summary). When
        PriceCache supplies live prices for STK/ETF, prefer market value;
        funds and unfetched positions fall back to cost basis. Implemented
        in plan 02-02 once PriceCache lands; for plan 02-01 we return the
        pure cost-basis sum so the dataclass is testable in isolation.
        """
        return sum(float(p.get("total_cost_basis_base") or 0.0) for p in self.positions)


class MemoryView:
    """Read-only adapter over TradingMemoryLog.load_entries().

    D-15: pure pass-through, no filtering, no transformation. M9 expands
    when reflection actually needs structured access. M2 ships read-only.
    """

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = config if config is not None else DEFAULT_CONFIG
        self._log = TradingMemoryLog(config=cfg)

    def recent(self, n: int = 10) -> list[dict]:
        """Return the last n entries (or fewer) as a list of dicts.

        A6 LOCKED: plain entries[-n:] — no as_of_date filtering, no
        look-ahead-bias guard. Look-ahead concern surfaces in M9.
        """
        entries = self._log.load_entries()
        if n <= 0:
            return []
        return entries[-n:]


@dataclass
class CycleContext:
    """Single ephemeral per-process bundle. Not persisted, not hashed."""
    portfolio: PortfolioContext
    prices: "PriceCache"   # forward ref — plan 02-02 ships PriceCache
    memory: MemoryView
    reconciled: bool


def _default_as_of_date() -> str:
    """Today's date if it's a weekday, else the most recent prior weekday.

    A3 LOCKED: pd.tseries.offsets.BDay().rollback() — weekend-only logic.
    Holiday calendars deferred to M9+ (XNYS in D-10 is shorthand for
    'skip weekends', confirmed in RESEARCH Pitfall 4).
    """
    today = pd.Timestamp.today().normalize()
    return pd.tseries.offsets.BDay().rollback(today).date().isoformat()


def _compute_reconciled(
    conn,
    *,
    account_id: str,
    as_of_date: str,
) -> bool:
    """True iff no BLOCKER row in latest recon log, excluding fund + SQ-0 conids.

    - D-01: read latest reconciliation_log only — never re-run inline.
    - D-02: empty log → False.
    - D-03 + D-05: filter out asset_class=='FUND' and SQ-0 (zero-trade) conids.
    - A2: SQ-0 set computed dynamically via get_zero_trade_conids.
    """
    latest = ledger_store.get_latest_reconciliation(
        conn, account_id=account_id, as_of_date=as_of_date,
    )
    if not latest:
        return False  # D-02

    positions = ledger_store.get_positions_snapshot(
        conn, account_id=account_id, as_of_date=as_of_date,
    )
    fund_conids = {p["con_id"] for p in positions if p.get("asset_class") == "FUND"}
    sq0_conids = ledger_store.get_zero_trade_conids(
        conn, account_id=account_id, as_of_date=as_of_date,
    )
    excluded = fund_conids | sq0_conids

    return all(
        r.get("severity") != "BLOCKER" or r["con_id"] in excluded
        for r in latest
    )


def build_cycle_context(
    as_of_date: Optional[str] = None,
    account_id: Optional[str] = None,
) -> CycleContext:
    """Assemble a fresh CycleContext from ledger.db. Never raises on reconcile failure.

    - as_of_date None → _default_as_of_date() (D-10 weekend rollback)
    - account_id None → caller must resolve before calling (cli/show.py
      uses _resolve_account); factory does not infer.
    - reconciled=False is returned, never raised (CYCL-08).
    """
    if account_id is None:
        raise ValueError(
            "account_id is required; resolve via _resolve_account before calling"
        )
    if as_of_date is None:
        as_of_date = _default_as_of_date()

    # Late import to avoid Plan-02-02 dependency at module-import time.
    from tradingagents.cycle.prices import PriceCache  # noqa: WPS433
    from tradingagents.cycle.cash import (
        aggregate_cash_by_currency,
        cash_from_report_snapshot,
    )

    with ledger_store.open_db() as conn:
        positions = ledger_store.get_positions_snapshot(
            conn, account_id=account_id, as_of_date=as_of_date,
        )
        reconciled = _compute_reconciled(
            conn, account_id=account_id, as_of_date=as_of_date,
        )
        base_currency = ledger_store.get_base_currency(conn, account_id=account_id)
        cash_report_rows = ledger_store.get_cash_report_snapshot(
            conn, account_id=account_id, as_of_date=as_of_date,
        )
        cash_flows = (
            []
            if cash_report_rows
            else ledger_store.get_cash_flows(
                conn, account_id=account_id, as_of_date=as_of_date,
            )
        )

    if cash_report_rows:
        cash = cash_from_report_snapshot(cash_report_rows, base_currency=base_currency)
    else:
        logger.info(
            "no IBKR CashReport snapshot for account %s; falling back to the "
            "ledger_cash_flows reconstruction (non-trade flows only, a known "
            "lower bound)",
            account_id,
        )
        cash = aggregate_cash_by_currency(cash_flows, base_currency=base_currency)

    if cash.degraded:
        logger.warning(
            "cash base total degraded for account %s: currencies %s excluded "
            "from cash_total_base (missing FX rate or CashReport coverage)",
            account_id, cash.degraded_currencies,
        )

    portfolio = PortfolioContext(
        as_of_date=as_of_date,
        account_id=account_id,
        positions=positions,
        cash_by_ccy=cash.by_currency,
        cash_base_currency=cash.base_currency,
        cash_total_base=cash.total_base,
        cash_degraded=cash.degraded,
        cash_degraded_currencies=cash.degraded_currencies,
    )
    return CycleContext(
        portfolio=portfolio,
        prices=PriceCache(as_of_date=as_of_date),
        memory=MemoryView(),
        reconciled=reconciled,
    )
