"""Replay one or more local IBKR Activity Flex XML files into the ledger.

The raw statements remain private local data. Each source is copied into the
configured ledger XML archive under a deterministic SHA-based run id before it
is parsed, providing an auditable and idempotent historical import.

Usage::

    python -m tradingagents.storage.ledger_backfill_xml \
      --query-id 1619916 statement-2025.xml statement-2026.xml
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import time
from pathlib import Path

from tradingagents.dataflows.ibkr.flex_parser import parse_activity_xml
from tradingagents.dataflows.ibkr.flex_client import _xml_dir
from tradingagents.storage import ledger_store


def import_xml_file(
    path: Path,
    *,
    query_id: int,
    db_path: Path | None = None,
    xml_dir: Path | None = None,
    dry_run: bool = False,
) -> tuple[object, dict | None]:
    """Archive, parse and optionally persist one local Activity Flex XML."""
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    run_id = f"flex_import_{query_id}_{sha[:16]}"
    archive_dir = xml_dir or _xml_dir()
    archived_path = archive_dir / f"{run_id}.xml"
    if not dry_run:
        archive_dir.mkdir(parents=True, exist_ok=True)
        if not archived_path.exists():
            shutil.copyfile(path, archived_path)
    result = parse_activity_xml(
        data,
        run_id=run_id,
        query_id=query_id,
        pulled_at=time.time(),
        xml_path=str(archived_path),
        xml_sha256=sha,
    )
    if dry_run:
        return result, None
    with ledger_store.open_db(db_path) as conn:
        counts = ledger_store.write_pull_result(conn, result)
    return result, counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Replay local IBKR Activity Flex XML into ledger.db"
    )
    parser.add_argument("paths", nargs="+", help="Activity Flex XML files")
    parser.add_argument("--query-id", type=int, required=True)
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--xml-dir", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    for raw_path in args.paths:
        path = Path(raw_path).expanduser()
        if not path.is_file():
            print(f"error: XML file does not exist: {path}", file=sys.stderr)
            return 2
        result, counts = import_xml_file(
            path,
            query_id=args.query_id,
            db_path=args.db,
            xml_dir=args.xml_dir,
            dry_run=args.dry_run,
        )
        print(
            f"{path.name}: nav_days={len(result.equity_summaries)} "
            f"flows={len(result.cash_flows)} actions={len(result.corporate_actions)} "
            f"nav_changes={len(result.nav_changes)}"
        )
        if counts is not None:
            print(f"  persisted: {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
