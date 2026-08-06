"""One-shot backfill: reconstruct full_states_log_{date}.json files for past
analyses that ran before the web worker started persisting state logs.

Walks two sources:

1. ``~/.tradingagents/logs/{TICKER}/{YYYY-MM-DD}/reports/*.md`` — per-section
   markdown produced by the CLI's ``save_report_section_decorator``. Provides
   the seven top-level fields.
2. ``./reports/{TICKER}_{YYYYMMDD}_{HHMMSS}/{1_analysts,2_research,...}/*.md``
   — pretty-formatted CLI reports. Provides the bull/bear/manager and
   aggressive/conservative/neutral sub-team breakdowns that the per-section
   markdown collapses into ``investment_plan`` / ``final_trade_decision``.

Idempotent: skips any state log that already exists unless ``--force`` is
passed. Prints what it wrote.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _results_root() -> Path:
    return Path(
        os.environ.get(
            "TRADINGAGENTS_RESULTS_DIR",
            str(Path.home() / ".tradingagents" / "logs"),
        )
    ).expanduser()


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _find_pretty_dir(ticker: str, trade_date: str) -> Path | None:
    """Match ``reports/{TICKER}_{YYYYMMDD}_*`` for given ticker+date.

    Returns the most recent match (by mtime) when several exist for the
    same date — typical when a run was re-executed.
    """
    pretty_root = _project_root() / "reports"
    if not pretty_root.exists():
        return None
    date_compact = trade_date.replace("-", "")
    prefix = f"{ticker}_{date_compact}_"
    candidates = sorted(
        (p for p in pretty_root.iterdir() if p.is_dir() and p.name.startswith(prefix)),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return candidates[0] if candidates else None


def _build_payload(
    ticker: str,
    trade_date: str,
    section_dir: Path,
    pretty_dir: Path | None,
) -> dict:
    market = _read(section_dir / "market_report.md")
    sentiment = _read(section_dir / "sentiment_report.md")
    news = _read(section_dir / "news_report.md")
    fundamentals = _read(section_dir / "fundamentals_report.md")
    investment_plan = _read(section_dir / "investment_plan.md")
    trader_plan = _read(section_dir / "trader_investment_plan.md")
    final_decision = _read(section_dir / "final_trade_decision.md")

    bull = bear = manager = ""
    aggressive = conservative = neutral = ""
    if pretty_dir is not None:
        bull = _read(pretty_dir / "2_research" / "bull.md")
        bear = _read(pretty_dir / "2_research" / "bear.md")
        manager = _read(pretty_dir / "2_research" / "manager.md")
        aggressive = _read(pretty_dir / "4_risk" / "aggressive.md")
        conservative = _read(pretty_dir / "4_risk" / "conservative.md")
        neutral = _read(pretty_dir / "4_risk" / "neutral.md")

    decision = _extract_rating(final_decision)

    payload = {
        "company_of_interest": ticker,
        "trade_date": trade_date,
        "market_report": market,
        "sentiment_report": sentiment,
        "news_report": news,
        "fundamentals_report": fundamentals,
        "investment_debate_state": {
            "bull_history": bull,
            "bear_history": bear,
            "history": "",
            "current_response": "",
            "judge_decision": manager or investment_plan,
        },
        "trader_investment_decision": trader_plan,
        "risk_debate_state": {
            "aggressive_history": aggressive,
            "conservative_history": conservative,
            "neutral_history": neutral,
            "history": "",
            "judge_decision": final_decision,
        },
        "investment_plan": investment_plan,
        "final_trade_decision": final_decision,
        "meta": {
            "source": "backfill",
            "decision": decision,
            "pretty_report_dir": str(pretty_dir) if pretty_dir else None,
        },
    }
    return payload


_RATING_RE = re.compile(r"\*\*Rating\*\*:\s*([A-Za-z]+)", re.MULTILINE)


def _extract_rating(text: str) -> str | None:
    if not text:
        return None
    m = _RATING_RE.search(text)
    if m:
        word = m.group(1).strip().capitalize()
        if word in {"Buy", "Sell", "Hold", "Overweight", "Underweight"}:
            return word
    return None


def _backfill_one(ticker_dir: Path, *, force: bool, dry_run: bool) -> list[str]:
    written: list[str] = []
    ticker = ticker_dir.name
    state_logs_dir = ticker_dir / "TradingAgentsStrategy_logs"

    for date_dir in ticker_dir.iterdir():
        if not date_dir.is_dir() or date_dir.name == "TradingAgentsStrategy_logs":
            continue
        section_dir = date_dir / "reports"
        if not section_dir.is_dir():
            continue

        trade_date = date_dir.name
        target = state_logs_dir / f"full_states_log_{trade_date}.json"
        if target.exists() and not force:
            print(f"  skip (exists): {target}")
            continue

        # Skip directories with no per-section markdown — backfill would
        # produce an empty payload (e.g. NASDAQ.IREN run that died early).
        if not any(section_dir.glob("*.md")):
            print(f"  skip (no per-section markdown): {section_dir}")
            continue

        pretty_dir = _find_pretty_dir(ticker, trade_date)
        payload = _build_payload(ticker, trade_date, section_dir, pretty_dir)

        if dry_run:
            print(f"  would write: {target} (pretty_dir={pretty_dir})")
            continue

        state_logs_dir.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, indent=4), encoding="utf-8")
        written.append(str(target))
        print(f"  wrote: {target} (pretty_dir={pretty_dir})")
    return written


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tickers",
        nargs="*",
        help="Restrict to specific tickers (default: all under results dir).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing state logs.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would change without writing.",
    )
    args = parser.parse_args()

    root = _results_root()
    if not root.exists():
        print(f"results dir not found: {root}", file=sys.stderr)
        return 1

    selected = set(t.upper() for t in args.tickers) if args.tickers else None  # noqa: C401  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
    total = 0
    for ticker_dir in sorted(root.iterdir()):
        if not ticker_dir.is_dir():
            continue
        if selected is not None and ticker_dir.name.upper() not in selected:
            continue
        print(f"ticker: {ticker_dir.name}")
        written = _backfill_one(ticker_dir, force=args.force, dry_run=args.dry_run)
        total += len(written)

    print(f"done. wrote {total} state log(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
