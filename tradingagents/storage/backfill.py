"""CLI: scan filesystem-canonical state logs and write rows into the SQLite index.

Walks every ``full_states_log_*.json`` under ``$TRADINGAGENTS_RESULTS_DIR``
(default ``~/.tradingagents/logs``), parses metadata + decision/horizon/price
target, and upserts an ``analyses`` row.

Idempotent: keyed on ``(ticker, trade_date, started_at)`` natural key.

Usage::

    python -m tradingagents.storage.backfill
    python -m tradingagents.storage.backfill --tickers IREN GLW
    python -m tradingagents.storage.backfill --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from tradingagents.storage.analysis_store import (
    make_run_id,
    open_db,
    upsert_full_run,
)
from tradingagents.storage.parsing import (
    extract_decision,
    parse_horizon,
    parse_price_target,
)


def _results_root() -> Path:
    return Path(
        os.environ.get(
            "TRADINGAGENTS_RESULTS_DIR",
            str(Path.home() / ".tradingagents" / "logs"),
        )
    ).expanduser()


def _payload_to_row(
    ticker: str,
    trade_date: str,
    state_log_path: Path,
    payload: dict,
) -> dict:
    """Map a state-log JSON payload to ``upsert_full_run`` kwargs."""
    meta = payload.get("meta") or {}

    # Started/completed timestamps. Web runs after goal 1 carry these in meta;
    # backfilled runs do not, so fall back to file mtime.
    file_mtime = state_log_path.stat().st_mtime
    started_at = float(meta.get("run_started_at") or file_mtime)
    completed_at = float(meta.get("run_completed_at") or file_mtime)

    final_decision = payload.get("final_trade_decision") or ""
    rating_raw, decision_bucket = extract_decision(final_decision)
    # Prefer meta-recorded decision if backend wrote it post-extraction.
    if meta.get("decision") and not rating_raw:
        rating_raw = meta["decision"]
        decision_bucket = (rating_raw or "").upper() or None

    price_target = parse_price_target(final_decision)
    h_min, h_max, h_raw = parse_horizon(final_decision)

    reports_dir = state_log_path.parent.parent / trade_date / "reports"
    reports_dir_str = str(reports_dir) if reports_dir.exists() else None
    pretty_dir = meta.get("pretty_report_dir")

    summary = {
        "key_levels": None,
        "top_risks": None,
    }

    return dict(  # noqa: C408  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
        run_id=make_run_id(ticker, trade_date, started_at),
        ticker=ticker.upper(),
        trade_date=trade_date,
        started_at=started_at,
        completed_at=completed_at,
        status=("completed" if final_decision else "error"),
        rating_raw=rating_raw,
        decision_bucket=decision_bucket,
        price_target=price_target,
        horizon_days_min=h_min,
        horizon_days_max=h_max,
        horizon_raw=h_raw,
        llm_provider=meta.get("llm_provider"),
        deep_think_llm=meta.get("deep_think_llm"),
        quick_think_llm=meta.get("quick_think_llm"),
        analysts=meta.get("analysts"),
        research_depth=meta.get("research_depth"),
        output_language=meta.get("output_language"),
        source=meta.get("source") or "backfill",
        llm_calls=int(meta.get("llm_calls") or 0),
        tool_calls=int(meta.get("tool_calls") or 0),
        tokens_in=int(meta.get("tokens_in") or 0),
        tokens_out=int(meta.get("tokens_out") or 0),
        state_log_path=str(state_log_path),
        reports_dir=reports_dir_str,
        pretty_report_dir=pretty_dir,
        state_summary=summary,
        job_id=meta.get("job_id"),
    )


def main() -> int:
    """Scan filesystem-canonical state logs and upsert ``analyses`` rows; return a shell exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tickers", nargs="*", help="Restrict to these tickers.")
    parser.add_argument("--dry-run", action="store_true", help="Print what would be written.")
    parser.add_argument(
        "--db", default=None, help="DB path (default: $TRADINGAGENTS_DB_PATH or ~/.tradingagents/db/analyses.db)"
    )
    args = parser.parse_args()

    root = _results_root()
    if not root.exists():
        print(f"results dir not found: {root}", file=sys.stderr)
        return 1

    selected: set[str] | None = (
        {t.upper() for t in args.tickers} if args.tickers else None
    )

    written = 0
    skipped = 0
    errors: list[str] = []

    db_path = Path(args.db).expanduser() if args.db else None

    with open_db(db_path) as conn:
        for ticker_dir in sorted(root.iterdir()):
            if not ticker_dir.is_dir():
                continue
            ticker = ticker_dir.name
            if selected is not None and ticker.upper() not in selected:
                continue

            state_logs_dir = ticker_dir / "TradingAgentsStrategy_logs"
            if not state_logs_dir.is_dir():
                skipped += 1
                continue

            for log_file in sorted(state_logs_dir.glob("full_states_log_*.json")):
                trade_date = log_file.stem.replace("full_states_log_", "")
                try:
                    payload = json.loads(log_file.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as e:
                    errors.append(f"{log_file}: {e}")
                    continue

                row_kwargs = _payload_to_row(ticker, trade_date, log_file, payload)
                if args.dry_run:
                    print(
                        f"  would upsert: {row_kwargs['run_id']} "
                        f"decision={row_kwargs['decision_bucket']} "
                        f"horizon={row_kwargs['horizon_days_min']}-{row_kwargs['horizon_days_max']}d"
                    )
                    continue

                try:
                    upsert_full_run(conn, **row_kwargs)
                    written += 1
                    print(f"  upserted: {row_kwargs['run_id']}")
                except Exception as e:
                    errors.append(f"{log_file}: {type(e).__name__}: {e}")

    print(f"done. wrote={written} skipped={skipped} errors={len(errors)}")
    for err in errors:
        print(f"  ERROR: {err}", file=sys.stderr)
    return 0 if not errors else 2


if __name__ == "__main__":
    sys.exit(main())
