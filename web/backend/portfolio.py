"""Web-safe portfolio helpers for the /api/portfolio endpoint (cockpit-m2 T1).

Two responsibilities, both deliberately web-safe (no ``typer``, never abort a
request):

- ``resolve_account_web`` — resolve the IBKR account id for a request. Same
  resolution order and DB inference query as ``cli.utils._resolve_account`` but
  it NEVER raises: on any failure (no account, missing/corrupt ledger DB) it
  returns ``None`` so the handler can degrade to an empty payload instead of a
  500. Do not reuse ``_resolve_account`` here — it raises ``typer.Exit``.

- ``build_portfolio_payload`` — assembles the cycle context and computes the
  full valuation payload: per-position market/cost value, NAV (the sum of those
  values, NOT the cost-only ``PortfolioContext.nav_eur`` proxy), weights,
  allocation-by-asset-class, and the ``nav_basis`` market/cost/mixed flag. Each
  position also carries a yfinance-safe ``analyst_ticker`` +
  ``ticker_unverified`` flag from ``map_analyst_ticker`` (T3). The three
  reconciliation states (no positions, unreconciled, reconciled) surface
  through ``reconciled`` + the (possibly empty) ``positions`` list.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from typing import Optional

from tradingagents.cycle.context import build_cycle_context
from tradingagents.storage import ledger_store

logger = logging.getLogger(__name__)


_PRICE_TTL_S = 900.0
_PRICE_CACHE: dict[tuple[str, str], tuple[Optional[float], float]] = {}
_PRICE_CACHE_LOCK = threading.Lock()  # guards _PRICE_CACHE writes; reads stay lock-free (GIL-atomic dict get)
_PRICE_BUDGET_S = 8.0  # < router's 10s wait_for; parallel fetch fills most tickers within it in one pass
_PRICE_MAX_WORKERS = 10


def _is_cache_fresh(ticker: str, as_of: str, now: float) -> bool:
    hit = _PRICE_CACHE.get((ticker.upper(), as_of))
    return hit is not None and hit[1] > now


def _cached_price(prices, ticker: str, asset_class: str, as_of: str) -> Optional[float]:
    key = (ticker.upper(), as_of)
    hit = _PRICE_CACHE.get(key)
    now = time.monotonic()
    if hit is not None and hit[1] > now:
        return hit[0]
    value = prices.get(ticker, asset_class)
    # Negative-cache None too, so unresolvable symbols are not re-fetched until TTL expiry.
    with _PRICE_CACHE_LOCK:
        _PRICE_CACHE[key] = (value, now + _PRICE_TTL_S)
    return value


def _get_price_budgeted(
    prices, ticker: str, asset_class: str, as_of: str, deadline: float
) -> Optional[float]:
    key = (ticker.upper(), as_of)
    hit = _PRICE_CACHE.get(key)
    now = time.monotonic()
    if hit is not None and hit[1] > now:
        return hit[0]
    if now >= deadline:
        return None
    return _cached_price(prices, ticker, asset_class, as_of)


def _prime_prices_parallel(
    prices, requests: dict[str, str], as_of: str, deadline: float
) -> None:
    """Concurrently fetch every uncached STK/ETF price into _PRICE_CACHE before the loop.

    Serial pricing spent the whole budget on a handful of the ~40 EU symbols per
    request; a short-lived local pool prices all resolvable tickers in one pass.
    The only shared state is _PRICE_CACHE (guarded by _PRICE_CACHE_LOCK); each
    worker just calls prices.get(). PriceCache's own _missing/_cache are never
    read on the web path, so their internal races are harmless here.
    """
    now = time.monotonic()
    if now >= deadline:
        return  # no budget left — the serial loop cost-bases everything
    pending_reqs = {
        ticker: ac
        for ticker, ac in requests.items()
        if not _is_cache_fresh(ticker, as_of, now)
    }
    if not pending_reqs:
        return

    executor = ThreadPoolExecutor(
        max_workers=min(_PRICE_MAX_WORKERS, len(pending_reqs))
    )
    try:
        future_to_key = {
            executor.submit(prices.get, ticker, ac): (ticker.upper(), as_of)
            for ticker, ac in pending_reqs.items()
        }
        pending = set(future_to_key)
        while pending:
            timeout = deadline - time.monotonic()
            if timeout <= 0:
                break  # budget spent; stragglers stay uncached -> cost basis, retried next request
            done, pending = wait(pending, timeout=timeout, return_when=FIRST_COMPLETED)
            if not done:
                break  # timed out with nothing newly completed
            expires_at = time.monotonic() + _PRICE_TTL_S
            for fut in done:
                try:
                    value = fut.result()
                except Exception:
                    value = None  # PriceCache.get already logs+swallows; defensive
                # Negative-cache None too, so unresolvable symbols are not re-fetched until TTL expiry.
                with _PRICE_CACHE_LOCK:
                    _PRICE_CACHE[future_to_key[fut]] = (value, expires_at)
    finally:
        executor.shutdown(wait=False)  # never block on stragglers past the deadline


# IBKR listing_exchange → yfinance suffix table.
# Source: yfinance exchange documentation + IBKR listingExchange XML attribute values.
_EXCHANGE_SUFFIX: dict[str, str] = {
    # European exchanges
    "XETRA":   ".DE",
    "IBIS":    ".DE",   # Frankfurt/IBIS = same yfinance suffix
    "AEB":     ".AS",   # Amsterdam - Euronext Amsterdam
    "AMS":     ".AS",   # Amsterdam variant
    "LSE":     ".L",    # London Stock Exchange
    "LSEETF":  ".L",    # LSE ETF segment
    "SBF":     ".PA",   # Paris - Euronext Paris
    "BVME":    ".MI",   # Milan - Borsa Italiana
    "EBS":     ".SW",   # Switzerland - SIX Swiss Exchange
    # US exchanges - no suffix in yfinance
    "NYSE":     "",
    "NASDAQ":   "",
    "ARCA":     "",     # NYSE Arca (ETFs)
    "BATS":     "",     # BATS exchange
    "AMEX":     "",
    "US":       "",     # generic US
}


def map_analyst_ticker(symbol: str, listing_exchange: Optional[str]) -> tuple[str, bool]:
    """Map an IBKR symbol + listingExchange to a yfinance-safe (analyst_ticker, ticker_unverified).

    Returns (symbol + suffix, False) for known exchanges.
    Returns (symbol, True) for unknown or missing exchange codes — callers
    should surface a 'verify ticker' caveat to the user.

    Does NOT call normalize_symbol() — that function handles crypto/forex
    aliases; this function handles EU/US exchange suffix routing only.
    """
    if listing_exchange is None:
        return symbol, True
    suffix = _EXCHANGE_SUFFIX.get(listing_exchange.upper())
    if suffix is None:
        return symbol, True   # unknown exchange — pass through, flag as unverified
    return f"{symbol}{suffix}", False


def resolve_account_web(account_id: Optional[str] = None) -> Optional[str]:
    """Resolve the account id for a web request; return ``None`` on any failure.

    Resolution order (mirrors ``cli.utils._resolve_account`` minus the abort):
      1. explicit ``account_id`` argument
      2. ``IBKR_ACCOUNT_ID`` environment variable
      3. DB inference — most-traded account in ``ledger_trades``

    Unlike the CLI resolver this function is web-safe: it never raises and never
    touches ``typer``. A missing account, an unreadable ledger DB, or an empty
    ledger all resolve to ``None``, letting the caller return a graceful empty
    payload rather than a 500.
    """
    if account_id:
        return account_id

    env_acct = os.environ.get("IBKR_ACCOUNT_ID")
    if env_acct:
        return env_acct

    try:
        with ledger_store.open_db() as conn:
            row = conn.execute(
                "SELECT account_id, COUNT(*) AS n FROM ledger_trades "
                "GROUP BY account_id ORDER BY n DESC LIMIT 1"
            ).fetchone()
    except Exception as exc:  # DB missing/corrupt/locked — degrade, never raise.
        logger.warning("resolve_account_web: DB inference failed: %s", exc)
        return None

    if row and row["account_id"]:
        return row["account_id"]
    return None


def latest_snapshot_date(account_id: str) -> Optional[str]:
    """Most recent positions_snapshot date for the account, or None if no snapshot exists."""
    try:
        with ledger_store.open_db() as conn:
            row = conn.execute(
                "SELECT MAX(as_of_date) AS d FROM positions_snapshot WHERE account_id = ?",
                (account_id,),
            ).fetchone()
    except Exception as exc:
        logger.warning("latest_snapshot_date lookup failed: %s", exc)
        return None
    return row["d"] if row and row["d"] else None


def build_portfolio_payload(
    account_id: Optional[str], as_of_date: Optional[str] = None
) -> dict:
    """Assemble the /api/portfolio payload with full valuation.

    ``account_id is None`` (unresolvable account) returns the graceful empty
    payload. Otherwise each position is valued at ``price × quantity`` for priced
    STK/ETF; funds and unfetched symbols fall back to cost basis. ``nav_eur`` is
    the sum of those per-position values and is the weight denominator — it is
    deliberately NOT ``PortfolioContext.nav_eur`` (a cost-only proxy).

    The three reconciliation states surface through ``reconciled`` + the
    ``positions`` list: no positions -> ``positions=[]`` + ``reconciled=False``;
    unreconciled -> ``positions!=[]`` + ``reconciled=False``; reconciled ->
    ``positions!=[]`` + ``reconciled=True``.

    Runs on a worker thread (offloaded by the router) because
    ``build_cycle_context`` touches the ledger DB synchronously.
    """
    if account_id is None:
        return {"reconciled": False, "positions": [], "nav_eur": 0, "account_id": None}

    # Resolve to the freshest stored snapshot: build_cycle_context's default
    # rolls back to the last business day, which misses a weekend snapshot.
    # None (no snapshot at all) falls through to that default.
    if as_of_date is None:
        as_of_date = latest_snapshot_date(account_id)
    ctx = build_cycle_context(account_id=account_id, as_of_date=as_of_date)
    prices = ctx.prices
    as_of = ctx.portfolio.as_of_date
    deadline = time.monotonic() + _PRICE_BUDGET_S

    # Prime STK/ETF prices concurrently so one cold-cache call fills every resolvable ticker; the loop is then cache hits.
    price_reqs = {
        map_analyst_ticker(p["symbol"], p.get("listing_exchange"))[0]: p["asset_class"]
        for p in ctx.portfolio.positions
        if p.get("asset_class") in ("STK", "ETF")
    }
    _prime_prices_parallel(prices, price_reqs, as_of, deadline)

    valued_positions: list[dict] = []
    for p in ctx.portfolio.positions:
        symbol = p["symbol"]
        asset_class = p["asset_class"]
        quantity = float(p.get("quantity") or 0.0)
        total_cost = float(p.get("total_cost_basis_base") or 0.0)

        analyst_ticker, ticker_unverified = map_analyst_ticker(
            symbol, p.get("listing_exchange")
        )
        price = _get_price_budgeted(prices, analyst_ticker, asset_class, as_of, deadline)
        if price is not None and quantity != 0:
            value = price * quantity
            value_basis = "market"
        else:
            value = total_cost
            value_basis = "cost"

        valued_positions.append(
            {
                "symbol": symbol,
                "asset_class": asset_class,
                "currency": p.get("currency"),
                "listing_exchange": p.get("listing_exchange"),
                "quantity": quantity,
                "avg_cost_base": float(p.get("avg_cost_base") or 0.0),
                "value": value,
                "value_basis": value_basis,
                "weight_pct": 0.0,
                "realized_pnl_ytd_base": float(p.get("realized_pnl_ytd_base") or 0.0),
                "analyst_ticker": analyst_ticker,
                "ticker_unverified": ticker_unverified,
            }
        )

    nav_eur = sum(vp["value"] for vp in valued_positions)

    if not valued_positions:
        nav_basis = "cost"
    else:
        market_count = sum(
            1 for vp in valued_positions if vp["value_basis"] == "market"
        )
        if market_count == len(valued_positions):
            nav_basis = "market"
        elif market_count == 0:
            nav_basis = "cost"
        else:
            nav_basis = "mixed"

    for vp in valued_positions:
        vp["weight_pct"] = (
            round(vp["value"] / nav_eur * 100, 4) if nav_eur != 0 else 0.0
        )

    allocation: dict[str, float] = {}
    for vp in valued_positions:
        allocation[vp["asset_class"]] = (
            allocation.get(vp["asset_class"], 0.0) + vp["value"]
        )
    allocation_list = [
        {
            "asset_class": ac,
            "value": round(v, 4),
            "weight_pct": round(v / nav_eur * 100, 4) if nav_eur != 0 else 0.0,
        }
        for ac, v in sorted(allocation.items())
    ]

    return {
        "reconciled": ctx.reconciled,
        "account_id": account_id,
        "as_of_date": ctx.portfolio.as_of_date,
        "nav_eur": round(nav_eur, 4),
        "nav_basis": nav_basis,
        "positions": valued_positions,
        "allocation_by_asset_class": allocation_list,
    }
