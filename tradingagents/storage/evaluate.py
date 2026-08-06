"""CLI: compute realized outcomes for past analyses, attaching them to the
``outcomes`` table. Stateless — same script works under launchd, systemd
timers, GitHub Actions cron, AWS EventBridge → Lambda, or Render Cron.

Logic per eligible row:

1. Determine ``horizon`` (``analyses.horizon_days_min`` if set, else ``--horizon``,
   else 30).
2. Skip if ``trade_date + horizon`` hasn't elapsed yet.
3. Skip if outcome already attached unless ``--refresh``.
4. yfinance: fetch entry/exit closes, SPY closes, sector ETF closes.
5. Compute alpha vs market and vs sector.
6. Tag earnings_in_window (yfinance ``ticker.calendar``).
7. Tag major_news_count (FinnHub already integrated).
8. ``was_correct`` per decision_bucket direction.

Usage::

    python -m tradingagents.storage.evaluate
    python -m tradingagents.storage.evaluate --since 2026-04-01
    python -m tradingagents.storage.evaluate --run-id IREN_2026-05-03_1778364163
    python -m tradingagents.storage.evaluate --horizon 30 --refresh
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import time

from tradingagents.storage.analysis_store import (
    attach_outcome,
    get_run,
    open_db,
    runs_needing_outcomes,
)

# Sector → sector ETF (S&P select). Used when stock has a recognised sector.
_SECTOR_ETF = {
    "Technology": "XLK",
    "Communication Services": "XLC",
    "Consumer Cyclical": "XLY",
    "Consumer Defensive": "XLP",
    "Financial Services": "XLF",
    "Healthcare": "XLV",
    "Industrials": "XLI",
    "Energy": "XLE",
    "Utilities": "XLU",
    "Real Estate": "XLRE",
    "Basic Materials": "XLB",
}

_BULLISH = {"BUY", "OVERWEIGHT"}
_BEARISH = {"SELL", "UNDERWEIGHT"}


def _close_at(ticker: str, target_date: dt.date, lookahead_days: int = 7) -> float | None:
    """Return the first available close on or after ``target_date``.

    Markets close weekends/holidays; we walk forward up to ``lookahead_days``.
    Returns ``None`` if yfinance has no data in that window.
    """
    import yfinance as yf

    end = target_date + dt.timedelta(days=lookahead_days + 1)
    try:
        hist = yf.Ticker(ticker).history(start=target_date.isoformat(), end=end.isoformat())
    except Exception:
        return None
    if hist is None or hist.empty:
        return None
    closes = hist.get("Close")
    if closes is None or closes.empty:
        return None
    try:
        return float(closes.iloc[0])
    except (IndexError, TypeError, ValueError):
        return None


def _sector_for(ticker: str) -> str | None:
    import yfinance as yf
    try:
        info = yf.Ticker(ticker).info or {}
    except Exception:
        return None
    sector = info.get("sector")
    return sector if isinstance(sector, str) else None


def _earnings_in_window(ticker: str, start: dt.date, end: dt.date) -> int:
    """Return 1 if any earnings event falls in [start, end], else 0."""
    import yfinance as yf
    try:
        cal = yf.Ticker(ticker).calendar
    except Exception:
        return 0
    if cal is None:
        return 0
    # Calendar shape varies between dict and DataFrame across yfinance versions.
    candidates: list = []
    if isinstance(cal, dict):
        candidates = cal.get("Earnings Date") or []
        if not isinstance(candidates, list):
            candidates = [candidates]
    else:
        try:
            row = cal.loc["Earnings Date"]
            candidates = list(row) if hasattr(row, "__iter__") else [row]
        except Exception:
            candidates = []
    for d in candidates:
        if d is None:
            continue
        if hasattr(d, "date"):
            d = d.date()
        if isinstance(d, dt.date) and start <= d <= end:
            return 1
    return 0


def _major_news_count(ticker: str, start: dt.date, end: dt.date) -> int:
    """Return news headline count in window via FinnHub (best-effort).

    Falls back to 0 if FinnHub credentials missing or call fails.
    """
    try:
        from tradingagents.dataflows.finnhub_utils import get_company_news
    except Exception:
        return 0
    try:
        items = get_company_news(ticker, start.isoformat(), end.isoformat())
    except Exception:
        return 0
    if not items:
        return 0
    try:
        return len(items)
    except Exception:
        return 0


def _correctness(decision_bucket: str | None, return_pct: float | None) -> int | None:
    if decision_bucket is None or return_pct is None:
        return None
    if decision_bucket in _BULLISH:
        return 1 if return_pct > 0 else 0
    if decision_bucket in _BEARISH:
        return 1 if return_pct < 0 else 0
    if decision_bucket == "HOLD":
        return 1 if abs(return_pct) <= 5.0 else 0
    return None


def _evaluate_one(conn, run: dict, horizon_override: int | None, default_horizon: int) -> bool:
    """Compute + attach outcome for a single ``analyses`` row. Returns True
    if a row was written."""
    ticker = run["ticker"]
    trade_date = run["trade_date"]
    decision_bucket = run.get("decision_bucket")

    try:
        entry_date = dt.datetime.strptime(trade_date, "%Y-%m-%d").date()
    except ValueError:
        print(f"  skip (bad trade_date): {run['run_id']}", file=sys.stderr)
        return False

    horizon = horizon_override or run.get("horizon_days_min") or default_horizon
    exit_date = entry_date + dt.timedelta(days=horizon)
    if exit_date > dt.date.today():
        print(f"  skip (not ripe): {run['run_id']} (exit={exit_date})")
        return False

    entry = _close_at(ticker, entry_date)
    exit_ = _close_at(ticker, exit_date)
    spy_entry = _close_at("SPY", entry_date)
    spy_exit = _close_at("SPY", exit_date)
    sector = _sector_for(ticker)
    sector_etf = _SECTOR_ETF.get(sector) if sector else None
    sec_entry = _close_at(sector_etf, entry_date) if sector_etf else None
    sec_exit = _close_at(sector_etf, exit_date) if sector_etf else None

    return_pct = ((exit_ - entry) / entry * 100.0) if entry and exit_ else None
    spy_return = ((spy_exit - spy_entry) / spy_entry * 100.0) if spy_entry and spy_exit else None
    sec_return = ((sec_exit - sec_entry) / sec_entry * 100.0) if sec_entry and sec_exit else None
    alpha_market = (return_pct - spy_return) if return_pct is not None and spy_return is not None else None
    alpha_sector = (return_pct - sec_return) if return_pct is not None and sec_return is not None else None

    earnings = _earnings_in_window(ticker, entry_date, exit_date)
    news_count = _major_news_count(ticker, entry_date, exit_date)
    correct = _correctness(decision_bucket, return_pct)

    attach_outcome(
        conn,
        run_id=run["run_id"],
        horizon_days=horizon,
        entry_price=entry,
        exit_price=exit_,
        return_pct=return_pct,
        benchmark_return=spy_return,
        sector_return=sec_return,
        sector_etf=sector_etf,
        alpha_vs_market=alpha_market,
        alpha_vs_sector=alpha_sector,
        earnings_in_window=earnings,
        major_news_count=news_count,
        was_correct=correct,
    )

    print(
        f"  evaluated: {run['run_id']} "
        f"return={return_pct:+.2f}% alpha_mkt={alpha_market:+.2f}% "
        f"alpha_sec={alpha_sector if alpha_sector is None else f'{alpha_sector:+.2f}%'} "
        f"correct={correct} earnings={earnings} news={news_count}"
        if return_pct is not None
        else f"  evaluated (partial): {run['run_id']} (price data missing)"
    )
    return True


def main() -> int:
    """Compute realised outcomes for eligible runs and write outcome rows; return a shell exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since", help="Only evaluate runs with trade_date >= this (YYYY-MM-DD).")
    parser.add_argument("--run-id", help="Evaluate exactly this run.")
    parser.add_argument("--horizon", type=int, help="Override horizon (days). Otherwise uses analyses.horizon_days_min or 30.")
    parser.add_argument("--default-horizon", type=int, default=30, help="Fallback horizon when row has no min set.")
    parser.add_argument("--refresh", action="store_true", help="Re-evaluate runs that already have outcome rows.")
    parser.add_argument("--dry-run", action="store_true", help="List eligible runs without writing.")
    args = parser.parse_args()

    written = 0
    skipped = 0

    with open_db() as conn:
        if args.run_id:
            row = get_run(conn, args.run_id)
            if not row:
                print(f"run not found: {args.run_id}", file=sys.stderr)
                return 1
            eligible = [row]
        else:
            eligible = runs_needing_outcomes(
                conn,
                today_unix=int(time.time()),
                default_horizon_days=args.default_horizon,
                refresh=args.refresh,
            )
            if args.since:
                eligible = [r for r in eligible if r["trade_date"] >= args.since]
                # rehydrate full rows for the evaluator
                eligible = [get_run(conn, r["run_id"]) for r in eligible]
                eligible = [r for r in eligible if r]

        print(f"eligible: {len(eligible)}")
        for run in eligible:
            if args.dry_run:
                print(f"  would evaluate: {run['run_id']}")
                continue
            try:
                if _evaluate_one(conn, run, args.horizon, args.default_horizon):
                    written += 1
                else:
                    skipped += 1
            except Exception as e:
                print(f"  error: {run['run_id']}: {type(e).__name__}: {e}", file=sys.stderr)

    print(f"done. wrote={written} skipped={skipped}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
