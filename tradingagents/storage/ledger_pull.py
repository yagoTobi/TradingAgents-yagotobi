"""CLI: pull a Flex Query from IBKR Web Service and persist to ledger.db.

Usage::

    # Use a query id directly
    python -m tradingagents.storage.ledger_pull --query-id 1234567 --kind tcf
    python -m tradingagents.storage.ledger_pull --query-id 1234568 --kind activity

    # Or pull via configured shorthand (reads default_config / env vars)
    python -m tradingagents.storage.ledger_pull --kind tcf
    python -m tradingagents.storage.ledger_pull --kind activity-daily
    python -m tradingagents.storage.ledger_pull --kind activity-ytd
    python -m tradingagents.storage.ledger_pull --kind performance-history

The pull is idempotent: re-running over the same period inserts zero new
rows because all natural keys (``ib_exec_id``, corp action key, cash flow
id) collide and ``INSERT OR IGNORE`` skips them.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

from dotenv import load_dotenv

# Load .env before importing default_config so env-driven defaults pick up
# IBKR_FLEX_TOKEN and the three query IDs.
load_dotenv()

from tradingagents.dataflows.ibkr import flex_client, flex_parser  # noqa: E402, I001  # load_dotenv() must run first
from tradingagents.dataflows.ibkr.models import FlexPullResult  # noqa: E402  # load_dotenv() must run first
from tradingagents.default_config import DEFAULT_CONFIG  # noqa: E402  # load_dotenv() must run first
from tradingagents.storage import ledger_store  # noqa: E402  # load_dotenv() must run first

logger = logging.getLogger(__name__)


_KIND_TO_CONFIG_KEY = {
    "tcf": ("ibkr_flex_query_id_tcf", "tcf"),
    "activity-daily": ("ibkr_flex_query_id_activity_daily", "activity"),
    "activity-ytd": ("ibkr_flex_query_id_activity_ytd", "activity"),
    "performance-history": (
        "ibkr_flex_query_id_performance_history",
        "activity",
    ),
}


def _resolve_query_id(kind: str, override: int | None) -> tuple[int, str]:
    """Returns (query_id, parser_kind). parser_kind is 'tcf' or 'activity'."""
    if kind not in _KIND_TO_CONFIG_KEY:
        raise SystemExit(f"unknown --kind {kind!r}. Choose: {', '.join(_KIND_TO_CONFIG_KEY)}")
    config_key, parser_kind = _KIND_TO_CONFIG_KEY[kind]
    if override is not None:
        return int(override), parser_kind
    raw = DEFAULT_CONFIG.get(config_key)
    if not raw:
        raise SystemExit(
            f"Query id for kind={kind!r} not configured. Set env var "
            f"{config_key.upper()} or pass --query-id."
        )
    try:
        return int(raw), parser_kind
    except ValueError as e:
        raise SystemExit(f"Invalid query id {raw!r} for kind={kind}: {e}") from e


def _parse(kind: str, fetch: flex_client.FlexFetchResult) -> FlexPullResult:
    if kind == "tcf":
        return flex_parser.parse_tcf_xml(
            fetch.xml_bytes,
            run_id=fetch.run_id,
            query_id=fetch.query_id,
            pulled_at=fetch.pulled_at,
            xml_path=fetch.xml_path,
            xml_sha256=fetch.xml_sha256,
        )
    return flex_parser.parse_activity_xml(
        fetch.xml_bytes,
        run_id=fetch.run_id,
        query_id=fetch.query_id,
        pulled_at=fetch.pulled_at,
        xml_path=fetch.xml_path,
        xml_sha256=fetch.xml_sha256,
    )


def main(argv: list[str] | None = None) -> int:
    """Pull an IBKR Flex Query, parse it, and persist to ledger.db; return a shell exit code."""
    parser = argparse.ArgumentParser(description="Pull an IBKR Flex Query and write to ledger.db")
    parser.add_argument("--kind", required=True, choices=sorted(_KIND_TO_CONFIG_KEY.keys()))
    parser.add_argument("--query-id", type=int, default=None, help="Override the configured query id")
    parser.add_argument("--token", default=None, help="Override IBKR_FLEX_TOKEN env var")
    parser.add_argument("--db", default=None, help="Override ledger DB path")
    parser.add_argument("--dry-run", action="store_true", help="Fetch + parse but skip DB write")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    token = args.token or DEFAULT_CONFIG.get("ibkr_flex_token") or os.environ.get("IBKR_FLEX_TOKEN")
    if not token:
        print("error: IBKR_FLEX_TOKEN not set (env var or DEFAULT_CONFIG['ibkr_flex_token'])", file=sys.stderr)
        return 2

    query_id, parser_kind = _resolve_query_id(args.kind, args.query_id)

    fetch = flex_client.fetch_xml(token=token, query_id=query_id)
    print(
        f"fetched run_id={fetch.run_id} sha256={fetch.xml_sha256[:12]}… "
        f"path={fetch.xml_path}"
    )

    result = _parse(parser_kind, fetch)
    print(
        f"parsed: trades={len(result.trades)} corp_actions={len(result.corporate_actions)} "
        f"cash_flows={len(result.cash_flows)} positions={len(result.positions)} "
        f"fx_rates={len(result.fx_rates)} instruments={len(result.instruments)} "
        f"nav_changes={len(result.nav_changes)}"
    )

    if args.dry_run:
        print("dry run — skipping DB write")
        return 0

    db_path = args.db
    with ledger_store.open_db(db_path) as conn:
        counts = ledger_store.write_pull_result(conn, result)
    print(f"persisted: {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
