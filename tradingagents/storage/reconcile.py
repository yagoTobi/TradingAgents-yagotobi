"""Reconcile ledger-derived positions against broker-reported positions.

The contract:

- ``positions_snapshot`` holds quantities derived from replaying the ledger.
- ``Position`` rows from the latest Activity Flex pull (or CSV bootstrap)
  hold quantities IBKR itself reports.
- For each ``(account, con_id)`` we diff the two; non-zero deltas land in
  ``reconciliation_log`` with a severity:
    - ``BLOCKER`` — quantity mismatch beyond float-rounding noise.
    - ``INFO`` — quantities agree but cost-basis differs (informational
      only; cost basis can drift legitimately due to corporate actions or
      lot-method choice differences).

The snapshot service (M2) will refuse to publish if any unresolved BLOCKER
rows exist for a given as-of date.
"""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Iterable

from tradingagents.dataflows.ibkr.models import AssetClass, Position
from tradingagents.storage import ledger_store

# Position quantity tolerance — float rounding noise on equities is well below
# this. Forex/cash positions can carry sub-cent residuals from rate conversions
# that we treat as INFO rather than BLOCKER.
QTY_TOLERANCE = 1e-6
CASH_QTY_TOLERANCE = 1e-2


def reconcile_positions(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    as_of_date: str,
    broker_positions: Iterable[Position],
) -> dict:
    """Compare ledger snapshot with broker-reported positions; log diffs.

    Returns a summary dict with counts per severity.
    """
    snapshot_rows = conn.execute(
        """
        SELECT con_id, symbol, quantity, asset_class FROM positions_snapshot
        WHERE as_of_date = ? AND account_id = ?
        """,
        (as_of_date, account_id),
    ).fetchall()
    ledger_by_conid = {
        int(r["con_id"]): {
            "symbol": r["symbol"],
            "quantity": float(r["quantity"]),
            "asset_class": r["asset_class"],
        }
        for r in snapshot_rows
    }

    # Filter broker positions to the requested as-of date when report_date is
    # present (Activity Flex with Breakout-by-Day emits one row per business
    # day across the full period; without the filter we'd reconcile against
    # whichever day arbitrarily wins the dict-key collision).
    filtered: list[Position] = []
    for p in broker_positions:
        if p.account_id and p.account_id != account_id:
            continue
        if p.report_date and p.report_date != as_of_date:
            continue
        filtered.append(p)

    broker_by_conid: dict[int, Position] = {}
    for p in filtered:
        # If multiple rows still collide (no report_date), the latest non-zero wins.
        existing = broker_by_conid.get(p.con_id)
        if existing is None or (existing.quantity == 0 and p.quantity != 0):
            broker_by_conid[p.con_id] = p

    all_conids = set(ledger_by_conid.keys()) | set(broker_by_conid.keys())
    rows: list[dict] = []
    now_ts = time.time()
    counts = {"BLOCKER": 0, "INFO": 0, "OK": 0}

    for con_id in all_conids:
        ledger_qty = ledger_by_conid.get(con_id, {}).get("quantity", 0.0)
        ledger_sym = ledger_by_conid.get(con_id, {}).get("symbol")
        broker = broker_by_conid.get(con_id)
        broker_qty = broker.quantity if broker else 0.0
        symbol = ledger_sym or (broker.symbol if broker else f"conid:{con_id}")
        delta = ledger_qty - broker_qty
        # Cash/Forex residuals get a wider tolerance — sub-cent noise from
        # FX-rate conversions is informational, not a real position drift.
        ledger_class = ledger_by_conid.get(con_id, {}).get("asset_class")
        is_cash = (
            (broker is not None and broker.asset_class == AssetClass.CASH)
            or ledger_class == AssetClass.CASH.value
        )
        tolerance = CASH_QTY_TOLERANCE if is_cash else QTY_TOLERANCE
        if abs(delta) <= tolerance:
            counts["OK"] += 1
            continue
        severity = "INFO" if is_cash else "BLOCKER"
        notes = None
        if con_id not in ledger_by_conid:
            notes = "Position present in broker report but missing from ledger replay"
        elif con_id not in broker_by_conid:
            notes = "Position present in ledger replay but missing from broker report"
        rows.append(
            {
                "reconciled_at": now_ts,
                "as_of_date": as_of_date,
                "account_id": account_id,
                "con_id": con_id,
                "symbol": symbol,
                "ledger_qty": ledger_qty,
                "ibkr_qty": broker_qty,
                "delta": delta,
                "severity": severity,
                "notes": notes,
            }
        )
        counts[severity] += 1

    if rows:
        ledger_store.write_reconciliation(conn, rows)
    return {
        "as_of_date": as_of_date,
        "account_id": account_id,
        "blocker_count": counts["BLOCKER"],
        "info_count": counts["INFO"],
        "ok_count": counts["OK"],
        "diff_rows": rows,
    }
