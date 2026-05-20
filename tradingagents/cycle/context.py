"""CycleContext: ephemeral per-process bundle of broker truth + memory + prices.

See .planning/phases/02-cycle-context-m2/ for the full contract. Key
invariants (locked in plan 02-01):
  - Pure dataclass — no __hash__, no persistence methods (CYCL-10)
  - reconciled=False does not raise (CYCL-08)
  - reconciled excludes funds and SQ-0 residuals (D-03, D-05)
  - Cash balance ships empty for M2 (A4 known gap)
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

    Cash balance ships empty for M2 (A4) — a TODO + WARNING log surfaces
    the gap. M3 NAV computation can use cost basis as a proxy until cash
    is materialized.
    """
    as_of_date: str
    account_id: str
    positions: list[dict] = field(default_factory=list)
    # TODO(M3): populate cash_by_ccy from ledger_cash_flows + ledger_trades.proceeds
    # — A4 deferral. CYCL-03 mentions cash; M2 ships empty per RESEARCH Open
    # Question 2 with WARNING log surfaced in build_cycle_context. See plan
    # 02-01 Decision Surface block at the bottom of the PLAN.md.
    cash_by_ccy: dict[str, float] = field(default_factory=dict)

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

    with ledger_store.open_db() as conn:
        positions = ledger_store.get_positions_snapshot(
            conn, account_id=account_id, as_of_date=as_of_date,
        )
        reconciled = _compute_reconciled(
            conn, account_id=account_id, as_of_date=as_of_date,
        )

    # A4: cash ships empty with WARNING log + TODO. Pitfall 3 in RESEARCH.
    # Decision Surface: CYCL-03 mentions cash; this plan ships cash_by_ccy={}
    # with WARNING + TODO(M3) per RESEARCH Open Question 2.
    logger.warning(
        "cash_by_ccy not materialized in M2 (known gap A4); "
        "PortfolioContext.cash_by_ccy={} until M3 wires cash flows + trade proceeds"
    )

    portfolio = PortfolioContext(
        as_of_date=as_of_date,
        account_id=account_id,
        positions=positions,
        cash_by_ccy={},
    )
    return CycleContext(
        portfolio=portfolio,
        prices=PriceCache(as_of_date=as_of_date),
        memory=MemoryView(),
        reconciled=reconciled,
    )
