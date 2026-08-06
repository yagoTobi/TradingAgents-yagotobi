"""CLI: rebuild positions_snapshot for one (account, as_of_date) from ledger.

Usage::

    python -m tradingagents.storage.ledger_snapshot --account U12126276 --as-of 2026-04-24

Replays the trade ledger (FIFO) up to the as-of date, writes one row per
non-zero position into ``positions_snapshot``. Materialized view — existing
rows for that key are deleted first.
"""

from __future__ import annotations

import argparse
import logging

from dotenv import load_dotenv

load_dotenv()

from tradingagents.storage import ledger_store  # noqa: E402, I001  # load_dotenv() must run first
from tradingagents.storage.positions import build_snapshot  # noqa: E402  # load_dotenv() must run first


def main(argv: list[str] | None = None) -> int:
    """Rebuild ``positions_snapshot`` for one account/as-of by replaying the ledger; return a shell exit code."""
    parser = argparse.ArgumentParser(description="Rebuild positions_snapshot from ledger")
    parser.add_argument("--account", required=True, help="IBKR account id, e.g. U12126276")
    parser.add_argument("--as-of", required=True, help="As-of date (YYYY-MM-DD)")
    parser.add_argument("--db", default=None, help="Override ledger DB path")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    with ledger_store.open_db(args.db) as conn:
        n = build_snapshot(conn, account_id=args.account, as_of_date=args.as_of)
    print(f"wrote {n} position rows for account={args.account} as_of={args.as_of}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
