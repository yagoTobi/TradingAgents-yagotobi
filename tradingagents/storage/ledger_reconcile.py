"""CLI: diff ledger-derived positions vs broker-reported positions.

Two modes for sourcing broker positions:

- ``--from-pull RUN_ID`` — parse the cached XML at ``flex_pulls.xml_path``
  for the given Activity Flex pull and use its OpenPositions section.
- ``--from-csv PATH`` — parse an Activity Statement CSV's Open Positions
  section.

The ledger snapshot for ``(account, as-of)`` must already exist; run
``ledger_snapshot`` first.

Usage::

    python -m tradingagents.storage.ledger_reconcile \\
        --account U12126276 --as-of 2026-04-24 --from-csv IBKR-Sample/U12126276_2025_2025.csv

    python -m tradingagents.storage.ledger_reconcile \\
        --account U12126276 --as-of 2026-04-24 --from-pull flex_1234568_20260423_20260423_1714000000
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from tradingagents.dataflows.ibkr import activity_csv_parser, flex_parser  # noqa: E402, I001  # load_dotenv() must run first
from tradingagents.dataflows.ibkr.models import Position  # noqa: E402  # load_dotenv() must run first
from tradingagents.storage import ledger_store  # noqa: E402  # load_dotenv() must run first
from tradingagents.storage.reconcile import reconcile_positions  # noqa: E402  # load_dotenv() must run first


def _positions_from_csv(path: str) -> list[Position]:
    result = activity_csv_parser.parse_activity_statement_csv(path)
    return result.positions


def _positions_from_pull(db_path: str | None, run_id: str) -> list[Position]:
    with ledger_store.open_db(db_path) as conn:
        row = conn.execute(
            "SELECT xml_path, query_id, pulled_at, period_from, period_to FROM flex_pulls WHERE run_id = ?",
            (run_id,),
        ).fetchone()
    if row is None:
        raise SystemExit(f"flex_pulls run_id not found: {run_id}")
    xml = Path(row["xml_path"]).read_bytes()
    parsed = flex_parser.parse_activity_xml(
        xml,
        run_id=run_id,
        query_id=int(row["query_id"]),
        pulled_at=float(row["pulled_at"]),
        xml_path=row["xml_path"],
        xml_sha256="",
    )
    return parsed.positions


def main(argv: list[str] | None = None) -> int:
    """Diff ledger-derived positions against broker-reported ones; return non-zero on a blocker."""
    parser = argparse.ArgumentParser(description="Reconcile ledger positions vs broker-reported positions")
    parser.add_argument("--account", required=True)
    parser.add_argument("--as-of", required=True, help="YYYY-MM-DD")
    parser.add_argument("--db", default=None)
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--from-csv", help="Path to an IBKR Activity Statement CSV")
    g.add_argument("--from-pull", help="flex_pulls.run_id of an Activity Flex pull")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.from_csv:
        broker_positions = _positions_from_csv(args.from_csv)
    else:
        broker_positions = _positions_from_pull(args.db, args.from_pull)

    # Inject the requested account_id onto positions whose ``account_id`` may
    # be empty (CSV bootstrap fills it from the Account Information section,
    # so this is only a safety net for hand-edited fixtures).
    normalized: list[Position] = []
    for p in broker_positions:
        if not p.account_id:
            p.account_id = args.account
        normalized.append(p)

    with ledger_store.open_db(args.db) as conn:
        summary = reconcile_positions(
            conn,
            account_id=args.account,
            as_of_date=args.as_of,
            broker_positions=normalized,
        )

    print(
        f"reconciliation: account={summary['account_id']} as_of={summary['as_of_date']} "
        f"OK={summary['ok_count']} INFO={summary['info_count']} BLOCKER={summary['blocker_count']}"
    )
    if summary["blocker_count"]:
        print("BLOCKER rows:")
        for r in summary["diff_rows"][:25]:
            print(f"  conid={r['con_id']} symbol={r['symbol']} ledger={r['ledger_qty']:.6f} ibkr={r['ibkr_qty']:.6f} delta={r['delta']:.6f} notes={r.get('notes') or ''}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
