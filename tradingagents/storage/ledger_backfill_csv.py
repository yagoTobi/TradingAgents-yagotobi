"""CLI: bootstrap the ledger from IBKR Activity Statement CSVs.

Used once for pre-Flex-token history. The samples in ``IBKR-Sample/`` are
the canonical fixtures for this codepath.

Usage::

    python -m tradingagents.storage.ledger_backfill_csv --path IBKR-Sample/
    python -m tradingagents.storage.ledger_backfill_csv --path IBKR-Sample/U12126276_2025_2025.csv
    python -m tradingagents.storage.ledger_backfill_csv --path IBKR-Sample/ --dry-run

Idempotent: re-running emits zero new rows because synthetic exec ids are
deterministic over (account, symbol, datetime, qty, price).
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from tradingagents.dataflows.ibkr import activity_csv_parser  # noqa: E402, I001  # load_dotenv() must run first
from tradingagents.storage import ledger_store  # noqa: E402  # load_dotenv() must run first

logger = logging.getLogger(__name__)


def _iter_csv_files(p: Path):
    if p.is_file():
        if p.suffix.lower() == ".csv":
            yield p
        return
    for child in sorted(p.glob("**/*.csv")):  # noqa: UP028  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
        yield child


def main(argv: list[str] | None = None) -> int:
    """Bootstrap the ledger from IBKR Activity Statement CSVs; return a shell exit code."""
    parser = argparse.ArgumentParser(description="Bootstrap ledger.db from IBKR Activity Statement CSVs")
    parser.add_argument("--path", required=True, help="CSV file or directory of CSVs")
    parser.add_argument("--db", default=None, help="Override ledger DB path")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    root = Path(args.path).expanduser()
    if not root.exists():
        print(f"error: path does not exist: {root}", file=sys.stderr)
        return 2

    files = list(_iter_csv_files(root))
    if not files:
        print(f"warning: no CSV files found at {root}", file=sys.stderr)
        return 0

    grand_totals = {"new_trades": 0, "new_corporate_actions": 0, "new_cash_flows": 0,
                    "fx_rates_upserted": 0, "instruments_upserted": 0, "positions_seen": 0}

    for path in files:
        print(f"-- {path}")
        result = activity_csv_parser.parse_activity_statement_csv(path)
        print(
            f"  parsed: trades={len(result.trades)} corp_actions={len(result.corporate_actions)} "
            f"cash_flows={len(result.cash_flows)} positions={len(result.positions)} "
            f"instruments={len(result.instruments)}"
        )
        if args.dry_run:
            continue
        with ledger_store.open_db(args.db) as conn:
            counts = ledger_store.write_pull_result(conn, result)
        print(f"  persisted: {counts}")
        for k, v in counts.items():
            grand_totals[k] = grand_totals.get(k, 0) + v

    if not args.dry_run:
        print(f"== grand totals: {grand_totals}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
