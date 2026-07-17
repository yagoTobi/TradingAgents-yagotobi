"""Web-safe portfolio helpers for the /api/portfolio endpoint (cockpit-m2 T1).

Two responsibilities, both deliberately web-safe (no ``typer``, never abort a
request):

- ``resolve_account_web`` — resolve the IBKR account id for a request. Same
  resolution order and DB inference query as ``cli.utils._resolve_account`` but
  it NEVER raises: on any failure (no account, missing/corrupt ledger DB) it
  returns ``None`` so the handler can degrade to an empty payload instead of a
  500. Do not reuse ``_resolve_account`` here — it raises ``typer.Exit``.

- ``build_portfolio_payload`` — T1 stub. Assembles the cycle context and returns
  a minimal payload shape. Valuation (nav_eur, positions, allocation) is filled
  in T2; for now those ship as zeros/empties.
"""

from __future__ import annotations

import logging
import os
from typing import Optional

from tradingagents.cycle.context import build_cycle_context
from tradingagents.storage import ledger_store

logger = logging.getLogger(__name__)


def resolve_account_web(account_id: Optional[str] = None) -> Optional[str]:
    """Resolve the account id for a web request; return ``None`` on any failure.

    Resolution order (mirrors ``cli.utils._resolve_account`` minus the abort):
      1. explicit ``account_id`` argument
      2. ``IBKR_ACCOUNT_ID`` environment variable
      3. DB inference — most-traded account in ``ledger_trades``

    Unlike the CLI resolver this function is web-safe: it never raises and never
    touches ``typer``. A missing account, an unreadable ledger DB, or an empty
    ledger all resolve to ``None``, letting the caller return a graceful empty
    payload rather than a 500.
    """
    if account_id:
        return account_id

    env_acct = os.environ.get("IBKR_ACCOUNT_ID")
    if env_acct:
        return env_acct

    try:
        with ledger_store.open_db() as conn:
            row = conn.execute(
                "SELECT account_id, COUNT(*) AS n FROM ledger_trades "
                "GROUP BY account_id ORDER BY n DESC LIMIT 1"
            ).fetchone()
    except Exception as exc:  # DB missing/corrupt/locked — degrade, never raise.
        logger.warning("resolve_account_web: DB inference failed: %s", exc)
        return None

    if row and row["account_id"]:
        return row["account_id"]
    return None


def build_portfolio_payload(
    account_id: Optional[str], as_of_date: Optional[str] = None
) -> dict:
    """Assemble the /api/portfolio payload. T1 stub — valuation lands in T2.

    ``account_id is None`` (unresolvable account) returns the graceful empty
    payload. Otherwise the cycle context is built and its reconciliation +
    as-of date are surfaced; nav/positions/allocation ship empty until T2.

    Runs on a worker thread (offloaded by the router) because
    ``build_cycle_context`` touches the ledger DB synchronously.
    """
    if account_id is None:
        return {"reconciled": False, "positions": [], "nav_eur": 0, "account_id": None}
    ctx = build_cycle_context(account_id=account_id, as_of_date=as_of_date)
    return {
        "reconciled": ctx.reconciled,
        "account_id": account_id,
        "as_of_date": ctx.portfolio.as_of_date,
        "nav_eur": 0,         # T2 fills this
        "nav_basis": "cost",  # T2 fills this
        "positions": [],      # T2 fills this
        "allocation_by_asset_class": [],  # T2 fills this
    }
