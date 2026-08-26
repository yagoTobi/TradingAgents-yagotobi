"""Trailing INSTRUMENT PRICE returns for a holding (cockpit task-21).

Computes the standard trailing price-return windows (5D, 2W, 1M, 3M, 6M, YTD,
1Y, 3Y, 5Y) for one instrument from a single daily close series. These are the
*price performance of the instrument itself* — deliberately DISTINCT from the
user's personal lot-adjusted P&L (``realized_pnl_ytd_base`` /
``unrealized_pnl_base`` on a position), which is money-weighted and untouched
here.

Two anchoring styles, both operating on TRADING DAYS present in the series
(never naive calendar-day indexing into the array):

- ``5D`` / ``2W`` are TRADING-DAY COUNTS: 5 and ~10 (a fortnight) trading rows
  back from the latest close. Weekends/holidays are simply absent from a
  trading-day-indexed series, so a row offset *is* a trading-day offset.
- ``1M`` .. ``5Y`` are CALENDAR OFFSETS: the target date is the latest date
  shifted back N months, then anchored to the nearest trading day AT OR BEFORE
  that target (standard "as of" anchoring; searches backward across
  weekend/holiday gaps).
- ``YTD`` anchors to the final trading close at or before December 31 of the
  previous calendar year. If that prior-year close is not available, YTD is
  ``None`` rather than a shortened return.

A window whose start date precedes the earliest available point returns
``None`` (JSON ``null``) — never 0, never a silently-shortened window. Every
failure path degrades to an all-``null`` shape; this module never raises for a
caller (web-safe, mirroring ``portfolio.fetch_price_history``).
"""

from __future__ import annotations

import bisect
import calendar
import datetime
import logging
import math
from concurrent.futures import ThreadPoolExecutor

from .portfolio import fetch_price_history

logger = logging.getLogger(__name__)

# 5D / 2W: (key, trading rows back from the latest close). A fortnight is ~10
# trading days; kept a row-count (consistent with 5D) so both honour the
# "5 TRADING days back, not 5 calendar days" convention.
_TRADING_DAY_WINDOWS: tuple[tuple[str, int], ...] = (
    ("5d", 5),
    ("2w", 10),
)

# 1M .. 5Y: (key, months back). Years are expressed as months so one calendar
# helper covers every window. Anchored to the nearest trading day at/before.
_CALENDAR_MONTH_WINDOWS: tuple[tuple[str, int], ...] = (
    ("1m", 1),
    ("3m", 3),
    ("6m", 6),
    ("1y", 12),
    ("3y", 36),
    ("5y", 60),
)

# Public, ordered list of the nine window keys. YTD sits beside the medium-term
# windows used by the portfolio heatmap.
WINDOW_KEYS: tuple[str, ...] = (
    "5d",
    "2w",
    "1m",
    "3m",
    "6m",
    "ytd",
    "1y",
    "3y",
    "5y",
)

# Longest window drives the single fetch. Ask for a hair over 5Y so the 5Y
# anchor (latest - 5Y) sits inside the returned series; the underlying loader
# caps history at 5Y, so requesting earlier is harmless.
_LONGEST_MONTHS = 60
_FETCH_BUFFER_DAYS = 7
_BATCH_MAX_WORKERS = 8


def _months_before(day: datetime.date, months: int) -> datetime.date:
    """``day`` shifted back ``months`` calendar months, clamping the day-of-month.

    e.g. 2024-03-31 back 1 month -> 2024-02-29 (Feb has no 31st).
    """
    total = day.year * 12 + (day.month - 1) - months
    year, month0 = divmod(total, 12)
    month = month0 + 1
    last_day = calendar.monthrange(year, month)[1]
    return datetime.date(year, month, min(day.day, last_day))


def _parse_date(value: object) -> datetime.date | None:
    """Parse an ISO ``YYYY-MM-DD`` (accepts a longer ISO datetime); None if unparseable."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.date.fromisoformat(value[:10])
    except ValueError:
        return None


def _clean_series(points: object) -> list[tuple[datetime.date, float]]:
    """Normalise raw ``[{date, close}]`` into a sorted, de-duped ``[(date, close)]``.

    Drops malformed rows and non-finite closes; on a duplicate date the
    last-seen close wins. Ascending by date.
    """
    by_date: dict[datetime.date, float] = {}
    if not isinstance(points, list):
        return []
    for point in points:
        if not isinstance(point, dict):
            continue
        day = _parse_date(point.get("date"))
        if day is None:
            continue
        raw_close = point.get("close")
        try:
            close = float(raw_close)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        if not math.isfinite(close):
            continue
        by_date[day] = close
    return sorted(by_date.items())


def empty_returns(ticker: str | None = None) -> dict:
    """The all-``null`` shape returned when no usable series is available."""
    return {
        "ticker": ticker,
        "as_of": None,
        "latest_close": None,
        "windows": dict.fromkeys(WINDOW_KEYS),
    }


def compute_returns(points: object, ticker: str | None = None) -> dict:
    """Derive all eight trailing price-return windows from one daily close series.

    ``points`` is ``[{date, close}, ...]`` (as produced by
    ``fetch_price_history``); order/dupes are tolerated. Returns the
    ``PriceReturns`` shape: ``ticker``, ``as_of`` (latest trading day),
    ``latest_close``, and ``windows`` mapping every key in ``WINDOW_KEYS`` to
    either ``{"pct", "start_date", "start_close"}`` or ``None``.

    ``pct`` is the trailing price return over the window in PERCENT
    (``(latest/anchor - 1) * 100``), rounded to 6 dp.
    """
    series = _clean_series(points)
    if not series:
        return empty_returns(ticker)

    dates = [day for day, _ in series]
    closes = [close for _, close in series]
    latest_date, latest_close = series[-1]
    n = len(series)

    def _window_at(index: int) -> dict | None:
        anchor_close = closes[index]
        if anchor_close == 0 or not math.isfinite(anchor_close):
            return None
        pct = round((latest_close / anchor_close - 1.0) * 100.0, 6)
        return {
            "pct": pct,
            "start_date": dates[index].isoformat(),
            "start_close": round(anchor_close, 4),
        }

    windows: dict[str, dict | None] = {}

    # Trading-day-count windows: N rows before the latest close.
    for key, rows_back in _TRADING_DAY_WINDOWS:
        index = n - 1 - rows_back
        windows[key] = _window_at(index) if index >= 0 else None

    # Calendar-offset windows: nearest trading day at/before (latest - N months).
    for key, months in _CALENDAR_MONTH_WINDOWS:
        target = _months_before(latest_date, months)
        # bisect_right - 1 is the last index whose date is <= target; -1 (target
        # precedes the earliest point) means the window is unsatisfiable -> null.
        index = bisect.bisect_right(dates, target) - 1
        windows[key] = _window_at(index) if index >= 0 else None

    # Year-to-date: final available trading close from the previous calendar
    # year. This is a price return, not the position's realized YTD P&L.
    prior_year_end = datetime.date(latest_date.year - 1, 12, 31)
    ytd_index = bisect.bisect_right(dates, prior_year_end) - 1
    windows["ytd"] = _window_at(ytd_index) if ytd_index >= 0 else None

    return {
        "ticker": ticker,
        "as_of": latest_date.isoformat(),
        "latest_close": round(latest_close, 4),
        "windows": windows,
    }


def _history_from_date(today: datetime.date | None = None) -> str:
    """ISO start date for the single fetch: ~5Y + buffer before ``today``."""
    today = today or datetime.date.today()
    start = _months_before(today, _LONGEST_MONTHS) - datetime.timedelta(days=_FETCH_BUFFER_DAYS)
    return start.isoformat()


def compute_returns_for_ticker(ticker: str, isin: str | None = None) -> dict:
    """Fetch up-to-5Y daily history ONCE, then derive all nine windows.

    The single ``fetch_price_history`` call (15-min cached, ISIN fallback) backs
    every window — no per-window HTTP. Blocking; callers offload it to the
    portfolio executor with a timeout (see the ``/portfolio/returns`` route),
    exactly like ``/portfolio/history`` handles ``fetch_price_history``.
    """
    points = fetch_price_history(ticker, _history_from_date(), isin)
    return compute_returns(points, ticker=ticker)


def empty_returns_batch(instruments: list[dict]) -> dict:
    """Return one keyed all-null item for every requested instrument."""
    return {
        "items": [
            {"key": item["key"], **empty_returns(item.get("ticker"))}
            for item in instruments
        ]
    }


def compute_returns_batch(instruments: list[dict]) -> dict:
    """Compute keyed price returns concurrently with per-instrument isolation.

    The router offloads this blocking helper once to the portfolio executor.
    This bounded inner pool prevents a large portfolio from serialising every
    remote history lookup while avoiding one shared-executor task per holding.
    Input order is preserved so the response remains deterministic.
    """
    if not instruments:
        return {"items": []}

    def _compute(item: dict) -> dict:
        key = item["key"]
        ticker = item["ticker"]
        try:
            returns = compute_returns_for_ticker(ticker, item.get("isin"))
        except Exception as exc:
            logger.warning("batch returns error for %s: %s", ticker, exc)
            returns = empty_returns(ticker)
        return {"key": key, **returns}

    worker_count = min(_BATCH_MAX_WORKERS, len(instruments))
    with ThreadPoolExecutor(
        max_workers=worker_count,
        thread_name_prefix="portfolio-returns",
    ) as executor:
        items = list(executor.map(_compute, instruments))
    return {"items": items}
