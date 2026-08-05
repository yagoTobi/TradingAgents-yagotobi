"""Cash-by-currency aggregation over ``ledger_cash_flows`` (closes A4 deferral).

Pure logic — no DB access. The row reader lives in
:func:`tradingagents.storage.ledger_store.get_cash_flows` and the base-currency
resolver in :func:`tradingagents.storage.ledger_store.get_base_currency`; this
module just folds those rows into a per-currency balance plus a base-currency
total, and honestly flags when a foreign-currency flow could not be converted.

Scope (Locked Decision D3): this sums NON-TRADE cash flows only — deposits,
withdrawals, interest, dividends, standalone fees, withholding tax, transfers.
It deliberately does NOT reconstruct cash from ``ledger_trades.proceeds`` (that
would double-count against positions_snapshot cost-basis tracking), so the
result is the net of external/non-trade cash movements, not the full brokerage
cash balance.

Data-quality flags mirror the existing top-level ``reconciled`` bool pattern in
web/backend/portfolio.py: a sibling flag that says "this number may be
incomplete", never raising.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from tradingagents.dataflows.ibkr.models import CashFlowType

# --- INCLUDE / EXCLUDE map -----------------------------------------------------
# Which flow_type values move the account's cash balance. IBKR CashTransactions
# carry SIGNED amounts (debits negative, credits positive), so the aggregation
# sums the signed amount directly — no sign flipping. The real ledger contains
# only DEPOSIT / DIVIDEND / FEE / INTEREST_RECEIVED / WITHHOLDING_TAX today (see
# .omo/evidence/task-17-cockpit-ux-repair.txt), but flow_type is TEXT NOT NULL
# with no CHECK, so we map the full CashFlowType enum space, not just what exists.
INCLUDED_CASH_FLOW_TYPES: frozenset[str] = frozenset({
    CashFlowType.DEPOSIT.value,            # external cash in (+)
    CashFlowType.WITHDRAWAL.value,         # external cash out (-)
    CashFlowType.INTEREST_RECEIVED.value,  # credit interest paid to account (+)
    CashFlowType.INTEREST_PAID.value,      # debit interest charged (-)
    CashFlowType.DIVIDEND.value,           # cash dividends credited (+)
    CashFlowType.WITHHOLDING_TAX.value,    # tax withheld on div/interest, debited (-)
    CashFlowType.FEE.value,                # standalone account fees debited (-);
                                           # VERIFIED standalone (XETRA-GOLD holding
                                           # fees), distinct from trade commissions
                                           # in ledger_trades.ib_commission -> no
                                           # double-count.
    CashFlowType.TRANSFER.value,           # internal cash transfer affecting cash (+/-)
})

# Excluded because its cash effect is unknown: _classify_cash_flow (flex_parser.py)
# emits OTHER for anything it cannot recognise. Summing it would corrupt the
# balance with unclassified rows, so it is dropped conservatively.
EXCLUDED_CASH_FLOW_TYPES: frozenset[str] = frozenset({
    CashFlowType.OTHER.value,
})


@dataclass(frozen=True)
class CashAggregation:
    """Per-currency cash from non-trade flows, plus a base-currency total.

    - ``by_currency``: native per-currency net of INCLUDED flows. FX-independent,
      therefore always complete and trustworthy.
    - ``total_base``: sum of all CONVERTIBLE flows expressed in ``base_currency``
      (base-currency flows always; foreign flows only when they carry an FX rate).
      When ``degraded`` is True this is an incomplete lower bound.
    - ``base_currency``: the account's base currency (derived, never hardcoded);
      ``None`` only when the ledger cannot resolve one.
    - ``degraded``: True iff at least one FOREIGN-currency flow lacked an FX rate
      (or ``base_currency`` is unknown), so ``total_base`` omits it.
    - ``degraded_currencies``: the foreign currencies that could not be fully
      converted, sorted for determinism.
    """
    by_currency: dict[str, float] = field(default_factory=dict)
    total_base: float = 0.0
    base_currency: Optional[str] = None
    degraded: bool = False
    degraded_currencies: tuple[str, ...] = ()


def aggregate_cash_by_currency(
    flows: list[dict],
    *,
    base_currency: Optional[str],
) -> CashAggregation:
    """Fold ``ledger_cash_flows`` rows into a :class:`CashAggregation`.

    Each ``flow`` dict must expose ``currency``, ``amount``, ``flow_type`` and
    ``fx_rate_to_base`` (the shape returned by ``ledger_store.get_cash_flows``).

    Null ``fx_rate_to_base`` policy (as specified):
      * currency == base_currency: treat a null rate as 1.0 (no conversion needed).
      * foreign currency + null rate: do NOT add to ``total_base`` (never silently
        summed) and mark that currency degraded.
      * ``base_currency is None``: no currency can be classified as base, so every
        currency with flows is treated as unconvertible -> degraded, total_base 0.
    """
    by_currency: dict[str, float] = {}
    total_base = 0.0
    degraded: set[str] = set()

    for flow in flows:
        flow_type = flow["flow_type"]
        if flow_type not in INCLUDED_CASH_FLOW_TYPES:
            continue  # excluded / unknown type: does not move the cash balance

        currency = flow["currency"]
        amount = float(flow["amount"])
        by_currency[currency] = by_currency.get(currency, 0.0) + amount

        fx = flow.get("fx_rate_to_base")
        if base_currency is not None and currency == base_currency:
            # Same currency as base: null rate is a 1.0 identity conversion.
            total_base += amount * (1.0 if fx is None else float(fx))
        elif base_currency is not None and fx is not None:
            # Foreign currency with a usable rate: convert into base.
            total_base += amount * float(fx)
        else:
            # Foreign + null rate, or base currency unknown: unconvertible.
            # Surface it as degraded rather than fabricating a rate or a zero.
            degraded.add(currency)

    return CashAggregation(
        by_currency=by_currency,
        total_base=total_base,
        base_currency=base_currency,
        degraded=bool(degraded),
        degraded_currencies=tuple(sorted(degraded)),
    )
