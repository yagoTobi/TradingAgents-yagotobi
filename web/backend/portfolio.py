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

import json
import logging
import os
import re
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

import yfinance as yf

from tradingagents.cycle.context import build_cycle_context
from tradingagents.storage import ledger_store

logger = logging.getLogger(__name__)


_PRICE_TTL_S = 900.0
_PRICE_CACHE: dict[tuple[str, str], tuple[float | None, float]] = {}
_PRICE_CACHE_LOCK = threading.Lock()  # guards _PRICE_CACHE writes; reads stay lock-free (GIL-atomic dict get)
# One shared deadline (now + this) bounds the price AND sector phases together, keeping combined wall clock < router's 10s.
_PRICE_BUDGET_S = 8.5
_PRICE_MAX_WORKERS = 10

# Sector cache is process-wide, keyed by TICKER.upper() (not as-of-dated — sectors are stable), with a 24h TTL.
_SECTOR_TTL_S = 86400.0
_SECTOR_CACHE: dict[str, tuple[str | None, float]] = {}
_SECTOR_CACHE_LOCK = threading.Lock()
_SECTOR_BUDGET_S = 4.0
_SECTOR_MAX_WORKERS = 8


def _is_cache_fresh(ticker: str, as_of: str, now: float) -> bool:
    hit = _PRICE_CACHE.get((ticker.upper(), as_of))
    return hit is not None and hit[1] > now


def _cached_price(prices, ticker: str, asset_class: str, as_of: str) -> float | None:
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
) -> float | None:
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


# ── Auto-seed subcategory classifier ─────────────────────────────────────────
# Deterministic, offline mapping of every ``instruments`` row to one of the 10
# seed buckets (T2): NEVER calls yfinance — asset-class + forex-pair shape decide
# first, then the same ordered keyword-rule style as ``_SECTOR_RULES``. Feeds
# ``seed_auto_subcategories``, which is override-safe (leaves ``source='user'``).

_AUTO_SEED_RULES: list[tuple[str, re.Pattern[str]]] = [
    # Order matters — first match wins.
    ("Cash / Liquidity", re.compile(
        r"MONEY\s?MARKET|\bMMF\b|\bXEON\b|\bCSH2?\b|ULTRASHORT|OVERNIGHT|LIQUID")),
    ("Crypto", re.compile(
        r"BITCOIN|ETHEREUM|\bETHER\b|CRYPTO|\bBTC\b|\bETH\b|SOLANA|\bETP\b")),
    ("Fixed Income", re.compile(
        r"\bBOND\b|TREASUR|\bGILTS?\b|\bGOVT\b|AGGREGATE|HIGH\s?YIELD|\bHY\b"
        r"|CORP\s*(?:BOND|1C|1D)\b|(?:EUR|EURO|USD|GBP|GLOBAL)\s?CORP\b"
        r"|\bMAT\s+[A-Z]{3}\d{2}\b")),
    ("Gold", re.compile(
        r"\bGOLD\b|XETRA.?GOLD|SILVER|PRECIOUS|BULLION")),
    ("REITs", re.compile(
        r"\bREITS?\b|REAL\s?ESTATE|PROPERTY")),
    ("Satellites", re.compile(
        r"HYDROGEN|CLEAN\s?ENERGY|SOLAR|WIND\s?ENERGY|RENEWABL|URANIUM|LITHIUM|COPPER"
        r"|ROBOTIC|CYBER|QUANTUM|ARTIFICIAL\s?INTEL|\bAI\b|DEFENCE|DEFENSE|AEROSPACE"
        r"|AGEING|DEMOGRAPH|INFRA(?:STRUCTURE)?|BUYBACK|BIOTECH|THEMATIC|DIGITAL"
        r"|RARE\s?EARTH|\bREMX\b")),
    ("Low Volatility / Quality", re.compile(
        r"MIN(?:IMUM)?\s?VOL|LOW\s?VOL|QUALITY|\bQUAL\b")),
    ("European Equity", re.compile(
        r"EUROPE|EUROZONE|\bEMU\b|STOXX|EURO\s?STOXX|EURO\s?600|\bDAX\b|MSCI\s?EUROPE")),
    ("Global Core Equity", re.compile(
        r"MSCI\s?WORLD|ALL[-\s]?WORLD|\bACWI\b|\bWORLD\b|GLOBAL\s?EQ"
        r"|S&P\s?500|SP\s?500|NASDAQ\s?100|TOTAL\s?MARKET|CORE\s?EQUITY")),
]

# IBKR descriptions are sometimes too abbreviated to classify reliably. These
# stable ISIN overrides cover the currently held instruments whose names lose
# the useful geography/theme words in the broker feed. They remain "auto"
# mappings: an explicit user assignment always wins in seed_auto_subcategories.
_AUTO_SEED_ISIN_BUCKETS: dict[str, str] = {
    # Global diversified and large-cap equity
    "US02079K3059": "Global Core Equity",       # Alphabet
    "US5949181045": "Global Core Equity",       # Microsoft
    "US67066G1040": "Global Core Equity",       # Nvidia
    "BMG611881019": "Global Core Equity",       # Liberty Global
    "IE0003R87OG3": "Global Core Equity",       # Avantis global small-cap value
    "IE00B4L5YC18": "Global Core Equity",       # MSCI emerging markets
    "IE00B42Z5J44": "Global Core Equity",       # MSCI Japan hedged
    "LU1130155606": "Global Core Equity",       # MSCI Canada
    "IE00B9F5YL18": "Global Core Equity",       # Asia Pacific ex-Japan
    "LU0659580079": "Global Core Equity",       # MSCI Japan
    # European equity
    "IT0005717696": "European Equity",          # Bending Spoons
    "ES0148396007": "European Equity",          # Inditex
    "IE00BQN1K901": "European Equity",          # MSCI Europe value
    "IE00B0M62S72": "European Equity",          # Euro dividend
    "IE00B53L4X51": "European Equity",          # FTSE MIB
    "IE00BSPLC298": "European Equity",          # Europe small-cap value
    "IE00B945VV12": "European Equity",          # FTSE Europe
    # Thematic and regional satellites
    "LU1681046006": "Satellites",               # Global biotech
    "LU1287022708": "Satellites",               # Pan Africa
    "AU0000185993": "Satellites",               # IREN
    "IE00B1XNHC34": "Satellites",               # Global clean energy
    "DE000A0Q4R02": "Satellites",               # Europe utilities
    "IE00B27YCK28": "Satellites",               # Emerging markets LatAm
    "DE000A0H08F7": "Satellites",               # Europe construction/materials
    "IE00BKWQ0H23": "Satellites",               # Europe health care
    # Defensive/fixed-income sleeves
    "IE00B6X2VY59": "Fixed Income",              # Global corporate bond, EUR hedged
    "IE00BGYWFL94": "Fixed Income",              # USD corporate bond, EUR hedged
    "IE00B9CQXS71": "Low Volatility / Quality",  # Global dividend
}

_FOREX_PAIR_RE = re.compile(r"^[A-Z]{3}\.[A-Z]{3}$")


def _auto_classify(
    description: str,
    symbol: str,
    asset_class: str,
    isin: str | None = None,
) -> str:
    """Classify an instrument to a seed subcategory label using ordered keyword rules.

    Deterministic and offline: ``asset_class`` and forex-pair symbol shape decide
    first, then stable ISIN overrides and the ``_AUTO_SEED_RULES`` keyword rules
    (first match wins), else the reserved ``"Unassigned"`` bucket.
    """
    if asset_class == "CASH":
        return "Cash / Liquidity"
    if _FOREX_PAIR_RE.match(symbol):
        return "Cash / Liquidity"
    exact_bucket = _AUTO_SEED_ISIN_BUCKETS.get((isin or "").upper())
    if exact_bucket:
        return exact_bucket
    text = f"{description or ''} {symbol}".upper()
    for label, pattern in _AUTO_SEED_RULES:
        if pattern.search(text):
            return label
    return "Unassigned"


def seed_auto_subcategories(conn) -> int:
    """Auto-classify every ``instruments`` row and UPSERT ``source='auto'`` mappings.

    NEVER overwrites a ``source='user'`` mapping — the user's explicit choice is
    permanent. Returns the number of rows written/updated. Imports
    ``ledger_store`` at call time to stay resilient to import ordering.
    """
    from tradingagents.storage import ledger_store

    buckets = ledger_store.list_subcategories(conn)
    label_to_id = {b["label"]: b["id"] for b in buckets}

    existing = ledger_store.get_instrument_subcategories(conn)
    user_keys = {k for k, v in existing.items() if v["source"] == "user"}

    instruments = conn.execute(
        "SELECT symbol, description, isin, asset_class FROM instruments"
    ).fetchall()

    count = 0
    for row in instruments:
        symbol = row["symbol"]
        description = row["description"] or ""
        isin = row["isin"]
        asset_class = row["asset_class"]

        key = ledger_store.make_instrument_key(isin, symbol)
        if key in user_keys:
            continue  # never overwrite a user choice

        label = _auto_classify(description, symbol, asset_class, isin)
        subcat_id = label_to_id.get(label, label_to_id.get("Unassigned"))
        if subcat_id is None:
            continue  # taxonomy not seeded yet (shouldn't happen)

        ledger_store.set_instrument_subcategory(conn, key, subcat_id, "auto")
        count += 1

    return count


# ── Sector classification ────────────────────────────────────────────────────
# yfinance only knows sectors for single stocks; ETFs/funds come back empty and
# used to pile into "Other". Keyword rules on the IBKR instrument name run
# FIRST so thematic holdings (gold miners, hydrogen, bond ladders) group
# meaningfully; the yfinance equity sector/category is the fallback. Bond
# patterns are deliberately narrow ("EUR CORP", "CORP BOND", iBonds
# "MAT SEP29") so company names like "MICROSOFT CORP" never match.

_SECTOR_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("Cash & Money Market", re.compile(
        r"MONEY\s?MARKET|\bMMF\b|ULTRASHORT|OVERNIGHT|\bXEON\b|\bCSH2?\b")),
    ("Crypto", re.compile(
        r"BITCOIN|ETHEREUM|\bETHER\b|CRYPTO|\bBTC\b|\bETH\b|SOLANA|\bETP\b")),
    ("Fixed Income", re.compile(
        r"BOND|TREASUR|\bGILTS?\b|\bGOVT\b|AGGREGATE|\bHY\b|HIGH\s?YIELD"
        r"|USDCPBD|\bMAT\s+[A-Z]{3}\d{2}\b"
        r"|(?:EUR|EURO|USD|GBP|GLOBAL)\s?CORP\b|CORP\s?(?:BOND|1C|1D)\b")),
    ("Gold & Miners", re.compile(
        r"GOLD|SILVER|PLATIN|PALLAD|PRECIOUS|\bMINERS?\b|MINING")),
    ("Clean Energy & Hydrogen", re.compile(
        r"HYDROGEN|CLEAN\s?(?:ENERGY|NRG)|\bCL\s?EN\b|SOLAR|WIND\s?ENERGY|RENEWABL|NEW\s?ENERGY")),
    ("Commodities", re.compile(
        r"COMMODIT|CRUDE|\bOIL\b|NATURAL\s?GAS|COPPER|URANIUM|LITHIUM")),
    ("Real Estate", re.compile(r"\bREITS?\b|REAL\s?ESTATE|PROPERTY")),
    ("Infrastructure", re.compile(r"\bINFRA(?:STRUCTURE)?\b")),
    ("Utilities", re.compile(r"UTILIT")),
    ("Technology", re.compile(
        r"SEMICONDUCTOR|\bCHIPS?\b|CYBER|QUANTUM|ROBOTIC|ARTIFICIAL\s?INTEL|\bAI\b|DIGITAL")),
    ("Defence & Aerospace", re.compile(r"DEFENCE|DEFENSE|AEROSPACE")),
    ("Healthcare & Biotech", re.compile(r"HEALTH\s?CARE|BIOTECH|PHARMA|MEDICAL")),
    ("Broad Market Equity", re.compile(
        r"MSCI|\bMSC?\b|FTSE|STOXX|S&P|SP\s?500|NASDAQ|RUSSELL|ACWI|ALL[-\s]?WORLD"
        r"|\bWORLD\b|EMERGING\s?M(?:AR)?KTS?|\bEM\s?(?:IMI|ASIA)\b|CORE\s?EQUITY"
        r"|DIVIDEND|\bVALUE\b|EQUITY|\bEQ\b|S/C|SM\s?CAP|SMALL\s?CAP"
        r"|\bDAX\b|EUROZONE|EURO?\s?600|AFRICA|AGEING|DEMOGRAPH|ALPHADX")),
]


def classify_sector(
    name: str | None,
    symbol: str,
    asset_class: str,
    yf_sector: str | None,
) -> str:
    """Group a position into a portfolio-meaningful sector bucket."""
    if asset_class == "CASH":
        return "Cash & Money Market"
    text = f"{name or ''} {symbol} {yf_sector or ''}".upper()
    for label, pattern in _SECTOR_RULES:
        if pattern.search(text):
            return label
    if yf_sector:
        return yf_sector
    return "Other"


def _fetch_sector(ticker: str) -> str | None:
    try:
        info = yf.Ticker(ticker).get_info() or {}
        s = info.get("sector") or info.get("category")
        return s if s else None
    except Exception:
        return None


def _is_sector_cache_fresh(ticker: str, now: float) -> bool:
    hit = _SECTOR_CACHE.get(ticker.upper())
    return hit is not None and hit[1] > now


def _cached_sector(ticker: str) -> str | None:
    hit = _SECTOR_CACHE.get(ticker.upper())
    if hit is not None and hit[1] > time.monotonic():
        return hit[0]
    return None


def _prime_sectors_parallel(tickers: set[str], deadline: float) -> None:
    """Concurrently fetch uncached STK/ETF sectors into _SECTOR_CACHE; runs after pricing within the shared deadline."""
    now = time.monotonic()
    if now >= deadline:
        return
    pending_tickers = {t for t in tickers if not _is_sector_cache_fresh(t, now)}
    if not pending_tickers:
        return

    executor = ThreadPoolExecutor(
        max_workers=min(_SECTOR_MAX_WORKERS, len(pending_tickers))
    )
    try:
        future_to_ticker = {
            executor.submit(_fetch_sector, t): t.upper() for t in pending_tickers
        }
        pending = set(future_to_ticker)
        while pending:
            timeout = deadline - time.monotonic()
            if timeout <= 0:
                break
            done, pending = wait(pending, timeout=timeout, return_when=FIRST_COMPLETED)
            if not done:
                break
            expires_at = time.monotonic() + _SECTOR_TTL_S
            for fut in done:
                try:
                    sector = fut.result()
                except Exception:
                    sector = None
                # Negative-cache None too, so unresolved tickers are not re-fetched until TTL expiry.
                with _SECTOR_CACHE_LOCK:
                    _SECTOR_CACHE[future_to_ticker[fut]] = (sector, expires_at)
    finally:
        executor.shutdown(wait=False)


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


def map_analyst_ticker(symbol: str, listing_exchange: str | None) -> tuple[str, bool]:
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


def resolve_account_web(account_id: str | None = None) -> str | None:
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


def latest_snapshot_date(account_id: str) -> str | None:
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


def _broker_position_values(account_id: str, as_of_date: str) -> dict[int, dict]:
    """Load the latest authoritative IBKR market/P&L rows for the snapshot."""
    try:
        with ledger_store.open_db() as conn:
            return ledger_store.get_broker_positions_snapshot(
                conn,
                account_id=account_id,
                as_of_date=as_of_date,
            )
    except Exception as exc:
        logger.warning("broker position snapshot load failed: %s", exc)
        return {}


def _broker_equity_summary(account_id: str, as_of_date: str) -> dict | None:
    """Load IBKR's exact base-currency account NAV for the snapshot."""
    try:
        with ledger_store.open_db() as conn:
            return ledger_store.get_broker_equity_summary(
                conn,
                account_id=account_id,
                as_of_date=as_of_date,
            )
    except Exception as exc:
        logger.warning("broker equity summary load failed: %s", exc)
        return None


def _positions_from_broker_snapshot(
    ledger_positions: list[dict],
    broker_positions: dict[int, dict],
) -> list[dict]:
    """Use IBKR OpenPositions for membership/quantity, with ledger enrichment.

    The FIFO replay is useful for lots and realized P&L, but it can drift when
    history is incomplete or the same execution arrived through two Flex
    queries.  When a broker snapshot exists, it therefore decides which
    positions are open and their current quantity.  Replay-only positions are
    excluded; broker-only positions are included.
    """
    if not broker_positions:
        return ledger_positions

    ledger_by_con_id = {
        int(position.get("con_id") or 0): position
        for position in ledger_positions
        if position.get("con_id") is not None
    }
    authoritative: list[dict] = []
    for con_id, broker in broker_positions.items():
        quantity = float(broker.get("quantity") or 0.0)
        if abs(quantity) < 1e-9:
            continue

        ledger = ledger_by_con_id.get(int(con_id), {})
        ledger_quantity = float(ledger.get("quantity") or 0.0)
        quantity_matches = bool(ledger) and abs(ledger_quantity - quantity) <= max(
            1e-6, abs(quantity) * 1e-8
        )
        broker_fx = (
            float(broker["fx_rate_to_base"])
            if broker.get("fx_rate_to_base") is not None
            else None
        )
        broker_cost_basis_base = (
            float(broker["cost_basis_native"]) * broker_fx
            if broker.get("cost_basis_native") is not None and broker_fx is not None
            else None
        )
        broker_avg_cost_base = (
            float(broker["cost_price"]) * broker_fx
            if broker.get("cost_price") is not None and broker_fx is not None
            else None
        )

        authoritative.append(
            {
                **ledger,
                "con_id": int(con_id),
                "symbol": broker.get("symbol") or ledger.get("symbol") or str(con_id),
                "asset_class": (
                    broker.get("asset_class") or ledger.get("asset_class") or "OTHER"
                ),
                "currency": broker.get("currency") or ledger.get("currency"),
                "quantity": quantity,
                "avg_cost_base": (
                    float(ledger.get("avg_cost_base") or 0.0)
                    if quantity_matches
                    else float(broker_avg_cost_base or 0.0)
                ),
                "total_cost_basis_base": (
                    float(ledger.get("total_cost_basis_base") or 0.0)
                    if quantity_matches
                    else float(broker_cost_basis_base or 0.0)
                ),
                # Stale lots must not be attached to a different broker quantity.
                "lots_json": ledger.get("lots_json", "[]") if quantity_matches else "[]",
            }
        )
    return authoritative


def _instrument_names(con_ids) -> dict[int, str]:
    """Map con_id -> instruments.description via one query; web-safe (empty dict on failure)."""
    ids = [c for c in con_ids if c is not None]
    if not ids:
        return {}
    placeholders = ",".join("?" for _ in ids)
    try:
        with ledger_store.open_db() as conn:
            rows = conn.execute(
                f"SELECT con_id, description FROM instruments WHERE con_id IN ({placeholders})",
                ids,
            ).fetchall()
    except Exception as exc:
        logger.warning("_instrument_names lookup failed: %s", exc)
        return {}
    return {r["con_id"]: r["description"] for r in rows if r["description"]}


def _instrument_isins(con_ids) -> dict[int, str]:
    """Map con_id -> instruments.isin via one query; web-safe (empty dict on failure)."""
    ids = [c for c in con_ids if c is not None]
    if not ids:
        return {}
    placeholders = ",".join("?" for _ in ids)
    try:
        with ledger_store.open_db() as conn:
            rows = conn.execute(
                f"SELECT con_id, isin FROM instruments WHERE con_id IN ({placeholders})",
                ids,
            ).fetchall()
    except Exception as exc:
        logger.warning("_instrument_isins lookup failed: %s", exc)
        return {}
    return {r["con_id"]: r["isin"] for r in rows if r["isin"]}


def _parse_lots(lots_json, currency) -> list[dict]:
    """Parse positions_snapshot.lots_json into lot dicts; [] on empty/malformed JSON."""
    if not lots_json:
        return []
    try:
        raw = json.loads(lots_json)
    except (ValueError, TypeError):
        return []
    if not isinstance(raw, list):
        return []
    lots: list[dict] = []
    for lot in raw:
        if not isinstance(lot, dict):
            continue
        trade_dt = lot.get("trade_dt")
        lots.append(
            {
                "trade_dt": trade_dt.split(" ")[0] if isinstance(trade_dt, str) else None,
                "quantity": lot.get("qty_remaining"),
                "price_native": lot.get("price_native"),
                "currency": currency,
            }
        )
    return lots


def build_portfolio_payload(
    account_id: str | None, as_of_date: str | None = None
) -> dict:
    """Assemble the /api/portfolio payload with full valuation.

    ``account_id is None`` (unresolvable account) returns the graceful empty
    payload. When available, IBKR OpenPositions defines current holdings and
    IBKR's base-currency equity summary defines headline NAV exactly, including
    dividend and interest accruals. Ledger replay and public prices are fallback
    enrichment only.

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
    _broker_positions = _broker_position_values(account_id, as_of)
    _broker_equity = _broker_equity_summary(account_id, as_of)
    positions = _positions_from_broker_snapshot(
        ctx.portfolio.positions,
        _broker_positions,
    )
    deadline = time.monotonic() + _PRICE_BUDGET_S

    names = _instrument_names({p.get("con_id") for p in positions})
    isins = _instrument_isins({p.get("con_id") for p in positions})

    # ── subcategory mapping (T3) ──────────────────────────────────────────
    # seed_auto_subcategories runs idempotently (skips user overrides) so a
    # fresh or upgraded DB is always classified without a separate step.
    try:
        with ledger_store.open_db() as _sub_conn:
            seed_auto_subcategories(_sub_conn)
            _subcategories = ledger_store.list_subcategories(_sub_conn)
            _instrument_subcat_map = ledger_store.get_instrument_subcategories(_sub_conn)
    except Exception as _sub_exc:
        logger.warning("subcategory load failed: %s", _sub_exc)
        _subcategories = []
        _instrument_subcat_map = {}
    _subcat_by_id = {b["id"]: b for b in _subcategories}
    _unassigned = next((b for b in _subcategories if b["label"] == "Unassigned"), None)
    _unassigned_stub = _unassigned or {"id": 0, "label": "Unassigned", "color_hex": "#6b7280"}
    _broker_fx_by_currency = {
        str(row["currency"]): float(row["fx_rate_to_base"])
        for row in _broker_positions.values()
        if row.get("currency") and row.get("fx_rate_to_base") is not None
    }

    # Prime STK/ETF prices concurrently so one cold-cache call fills every resolvable ticker; the loop is then cache hits.
    price_reqs = {
        map_analyst_ticker(p["symbol"], p.get("listing_exchange"))[0]: p["asset_class"]
        for p in positions
        if p.get("asset_class") in ("STK", "ETF")
    }
    _prime_prices_parallel(prices, price_reqs, as_of, deadline)
    # Sector priming runs after pricing, capped by its own budget but never past the shared deadline.
    _prime_sectors_parallel(
        set(price_reqs), min(deadline, time.monotonic() + _SECTOR_BUDGET_S)
    )

    valued_positions: list[dict] = []
    for p in positions:
        symbol = p["symbol"]
        asset_class = p["asset_class"]
        quantity = float(p.get("quantity") or 0.0)
        total_cost = float(p.get("total_cost_basis_base") or 0.0)
        broker_position = _broker_positions.get(int(p.get("con_id") or 0))
        broker_quantity_matches = (
            broker_position is not None
            and abs(float(broker_position["quantity"]) - quantity)
            <= max(1e-6, abs(quantity) * 1e-8)
        )
        broker_fx = (
            float(broker_position["fx_rate_to_base"])
            if broker_position is not None
            and broker_position.get("fx_rate_to_base") is not None
            else None
        )
        broker_market_value = (
            float(broker_position["market_value_native"])
            if broker_position is not None
            and broker_position.get("market_value_native") is not None
            else None
        )
        broker_unrealized_pnl = (
            float(broker_position["unrealized_pnl_native"])
            if broker_position is not None
            and broker_position.get("unrealized_pnl_native") is not None
            else None
        )
        broker_close_price = (
            float(broker_position["close_price"])
            if broker_position is not None
            and broker_position.get("close_price") is not None
            else None
        )
        broker_currency_matches = (
            broker_position is not None
            and broker_position.get("currency") == p.get("currency")
        )
        base_currency = ctx.portfolio.cash_base_currency
        external_fx = (
            1.0
            if base_currency is None or p.get("currency") == base_currency
            else _broker_fx_by_currency.get(str(p.get("currency") or ""), 1.0)
        )

        analyst_ticker, ticker_unverified = map_analyst_ticker(
            symbol, p.get("listing_exchange")
        )
        price = _get_price_budgeted(prices, analyst_ticker, asset_class, as_of, deadline)
        if (
            broker_quantity_matches
            and broker_fx is not None
            and broker_market_value is not None
            and broker_unrealized_pnl is not None
        ):
            # IBKR OpenPositions is authoritative for the user's actual open
            # position: its market value, FIFO unrealized P&L, and FX rate share
            # one report date and currency basis. This also covers funds and
            # exchange-specific symbols that public price lookup cannot resolve.
            value = broker_market_value * broker_fx
            unrealized_pnl_base = broker_unrealized_pnl * broker_fx
            value_basis = "market"
        elif (
            broker_currency_matches
            and broker_fx is not None
            and broker_close_price is not None
            and quantity != 0
        ):
            # The latest broker report can predate a buy/sell in the ledger
            # snapshot. Reprice the CURRENT quantity with that instrument's
            # latest authoritative mark instead of attaching stale P&L from the
            # old quantity.
            value = broker_close_price * quantity * broker_fx
            unrealized_pnl_base = value - total_cost
            value_basis = "market"
        elif price is not None and external_fx is not None and quantity != 0:
            value = price * quantity * external_fx
            unrealized_pnl_base = value - total_cost
            value_basis = "market"
        else:
            value = total_cost
            unrealized_pnl_base = None
            value_basis = "cost"

        lots = _parse_lots(p.get("lots_json"), p.get("currency"))
        lot_dates = [lot["trade_dt"] for lot in lots if lot["trade_dt"]]
        instrument_name = names.get(p.get("con_id")) or symbol
        yf_sector = (
            _cached_sector(analyst_ticker)
            if asset_class in ("STK", "ETF")
            else None
        )
        sector = classify_sector(instrument_name, symbol, asset_class, yf_sector)

        # instrument_key and subcategory
        _isin = isins.get(p.get("con_id"))
        _ikey = ledger_store.make_instrument_key(_isin, symbol)
        _subcat_mapping = _instrument_subcat_map.get(_ikey)
        if _subcat_mapping:
            _resolved_subcat = _subcat_by_id.get(_subcat_mapping["subcategory_id"], _unassigned_stub)
        else:
            # Snapshot rows can outlive or precede their instruments-table
            # metadata (REMX is a current example). Classify those positions
            # in-memory with the same deterministic rules instead of forcing
            # them into Unassigned. A later manual mapping still wins above.
            _auto_label = _auto_classify(instrument_name, symbol, asset_class, _isin)
            _resolved_subcat = next(
                (bucket for bucket in _subcategories if bucket["label"] == _auto_label),
                _unassigned_stub,
            )
        _subcat_out = {
            "id": _resolved_subcat["id"],
            "label": _resolved_subcat["label"],
            "color_hex": _resolved_subcat["color_hex"],
        }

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
                "name": names.get(p.get("con_id")) or symbol,
                "sector": sector,
                "unrealized_pnl_base": (
                    round(unrealized_pnl_base, 2)
                    if unrealized_pnl_base is not None
                    else None
                ),
                "isin": isins.get(p.get("con_id")),
                "instrument_key": _ikey,
                "subcategory": _subcat_out,
                "first_bought": min(lot_dates) if lot_dates else None,
                "lots": lots,
            }
        )

    # POSITIONS-ONLY denominator for every weight below — never cash-inclusive,
    # or per-position/allocation weights (asserted exactly by existing tests) shift.
    positions_value = sum(vp["value"] for vp in valued_positions)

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
            round(vp["value"] / positions_value * 100, 4) if positions_value != 0 else 0.0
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
            "weight_pct": round(v / positions_value * 100, 4) if positions_value != 0 else 0.0,
        }
        for ac, v in sorted(allocation.items())
    ]

    sector_allocation: dict[str, float] = {}
    for vp in valued_positions:
        sector_allocation[vp["sector"]] = (
            sector_allocation.get(vp["sector"], 0.0) + vp["value"]
        )
    allocation_by_sector = [
        {
            "sector": s,
            "value": round(v, 4),
            "weight_pct": round(v / positions_value * 100, 4) if positions_value != 0 else 0.0,
        }
        for s, v in sorted(
            sector_allocation.items(), key=lambda kv: kv[1], reverse=True
        )
    ]

    # Build allocation_by_subcategory — only buckets with >0 holdings, sorted by sort_order.
    _subcat_value_map: dict[int, float] = {}
    for vp in valued_positions:
        sid = vp["subcategory"]["id"]
        _subcat_value_map[sid] = _subcat_value_map.get(sid, 0.0) + vp["value"]

    _sort_order = {b["id"]: b.get("sort_order", 999) for b in _subcategories}
    allocation_by_subcategory = [
        {
            "id": sid,
            "label": _subcat_by_id[sid]["label"] if sid in _subcat_by_id else _unassigned_stub["label"],
            "color_hex": _subcat_by_id[sid]["color_hex"] if sid in _subcat_by_id else _unassigned_stub["color_hex"],
            "value": round(v, 4),
            "weight_pct": round(v / positions_value * 100, 4) if positions_value != 0 else 0.0,
        }
        for sid, v in sorted(_subcat_value_map.items(), key=lambda kv: _sort_order.get(kv[0], 999))
        if v > 0
    ]

    # ── Cash (T17 aggregation via PortfolioContext) ──────────────────────────
    # None when no cash flows -> empty-account payload and cash-free fixtures are
    # unchanged. total_base is a lower bound when cash_degraded (a foreign flow
    # lacked an FX rate); native by_currency amounts are always trustworthy.
    cash_by_ccy = ctx.portfolio.cash_by_ccy or {}
    cash_total_base = float(ctx.portfolio.cash_total_base or 0.0)
    cash_degraded = bool(ctx.portfolio.cash_degraded)

    cash = None
    if cash_by_ccy:
        cash = {
            "by_currency": [
                {"currency": ccy, "amount": round(amt, 2)}
                for ccy, amt in sorted(cash_by_ccy.items())
            ],
            "base_currency": ctx.portfolio.cash_base_currency,
            "total_base": round(cash_total_base, 2),
            "basis": "degraded" if cash_degraded else "confident",
            "degraded_currencies": list(ctx.portfolio.cash_degraded_currencies),
        }

    # IBKR's EquitySummaryByReportDateInBase is the exact account total,
    # including report-date dividend and interest accruals. Only reconstruct
    # from positions + cash when that authoritative summary is unavailable.
    if _broker_equity is not None:
        nav_eur = float(_broker_equity["total"])
        nav_degraded = False
    else:
        nav_eur = positions_value + cash_total_base
        nav_degraded = cash is not None and cash_degraded

    broker_report_date = (
        str(_broker_equity["report_date"])
        if _broker_equity is not None and _broker_equity.get("report_date")
        else next(
            (
                str(row["report_date"])
                for row in _broker_positions.values()
                if row.get("report_date")
            ),
            None,
        )
    )

    return {
        "reconciled": ctx.reconciled,
        "account_id": account_id,
        "as_of_date": broker_report_date or ctx.portfolio.as_of_date,
        "holdings_basis": "broker" if _broker_positions else "ledger",
        "nav_eur": round(nav_eur, 4),
        "nav_basis": nav_basis,
        "nav_degraded": nav_degraded,
        "cash": cash,
        "positions": valued_positions,
        "allocation_by_asset_class": allocation_list,
        "allocation_by_sector": allocation_by_sector,
        "allocation_by_subcategory": allocation_by_subcategory,
    }


# ── Daily close-price history (feat-portfolio-history-backend) ────────────────
# Powers the frontend sparkline (first_bought -> today). Process-wide cache keyed
# by (TICKER.upper(), from_date) with a 15-min TTL; like the price/sector caches
# it is intentionally web-safe — every failure path degrades to [] (never 500).
_HISTORY_TTL_S = 900.0
_HISTORY_CACHE: dict[tuple[str, str], tuple[list[dict], float]] = {}  # (TICKER, from) -> (points, expires_at)

# Symbol resolution (ISIN/ticker -> a Yahoo symbol that actually has data) is
# stable, so it gets its own long-lived cache separate from the 15-min points
# cache. Value is the ordered candidate list; None-of-them is cached as [].
_RESOLUTION_TTL_S = 24 * 3600.0
_RESOLUTION_CACHE: dict[str, tuple[list[str], float]] = {}

# For our EUR-denominated book, bias resolution toward European venues first
# (USD or EUR series are both acceptable — we just need a working one).
_PREFERRED_SUFFIX_ORDER = (".MI", ".DE", ".AS", ".PA", ".L", ".SW", ".BR", ".MC")


def _yahoo_search_symbols(query: str) -> list[str]:
    """ISIN or ticker -> candidate Yahoo symbols via the public search endpoint. [] on failure."""
    import json as _json
    import urllib.parse
    import urllib.request

    url = "https://query2.finance.yahoo.com/v1/finance/search?" + urllib.parse.urlencode(
        {"q": query, "quotesCount": 8, "newsCount": 0}
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = _json.load(resp)
    except Exception as exc:
        logger.warning("yahoo symbol search failed for %s: %s", query, exc)
        return []
    out: list[str] = []
    for q in data.get("quotes", []):
        sym = q.get("symbol")
        if sym and q.get("quoteType") in ("EQUITY", "ETF", "MUTUALFUND", "INDEX", None):
            out.append(sym)
    return out


def _rank_candidates(symbols: list[str], exclude: str) -> list[str]:
    """De-dupe (preserving order) and float preferred European suffixes to the front."""
    def rank(sym: str) -> int:
        up = sym.upper()
        for i, suf in enumerate(_PREFERRED_SUFFIX_ORDER):
            if up.endswith(suf):
                return i
        return len(_PREFERRED_SUFFIX_ORDER)

    deduped = list(dict.fromkeys(s for s in symbols if s.upper() != exclude.upper()))
    return sorted(deduped, key=rank)


def _resolve_candidates(analyst_ticker: str, isin: str | None) -> list[str]:
    """Ordered fallback symbols (ISIN search first, then bare-ticker search). Cached 24h."""
    import time

    cache_key = f"{analyst_ticker.upper()}|{(isin or '').upper()}"
    now = time.monotonic()
    hit = _RESOLUTION_CACHE.get(cache_key)
    if hit is not None and hit[1] > now:
        return hit[0]
    candidates: list[str] = []
    if isin and isin.strip():
        candidates += _yahoo_search_symbols(isin.strip())
    candidates += _yahoo_search_symbols(analyst_ticker)
    ranked = _rank_candidates(candidates, exclude=analyst_ticker)
    _RESOLUTION_CACHE[cache_key] = (ranked, now + _RESOLUTION_TTL_S)
    return ranked


def _load_points(symbol: str, from_date: str, today: str) -> list[dict]:
    """Daily [{date, close}] for one Yahoo symbol; [] on any failure (web-safe)."""
    try:
        import pandas as pd

        from tradingagents.dataflows.stockstats_utils import load_ohlcv
        df = load_ohlcv(symbol, today)
        if df is not None and not df.empty and "Close" in df.columns and "Date" in df.columns:
            frm = pd.to_datetime(from_date)
            sub = df[df["Date"] >= frm]
            return [
                {"date": pd.to_datetime(d).strftime("%Y-%m-%d"), "close": round(float(c), 4)}
                for d, c in zip(sub["Date"], sub["Close"])  # noqa: B905  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
                if pd.notna(c)
            ]
    except Exception as exc:   # NoMarketDataError, network, parse — all degrade to []
        logger.warning("fetch_price_history load failed for %s: %s", symbol, exc)
    return []


def fetch_price_history(
    analyst_ticker: str, from_date: str | None = None, isin: str | None = None
) -> list[dict]:
    """Daily [{date, close}] from `from_date`..today. [] on any failure (web-safe).

    Tries analyst_ticker first; if Yahoo has no series for it (e.g. a bare
    ``U3O8`` that needs an exchange suffix), falls back to symbols resolved from
    the ISIN, then from a bare-ticker search, taking the first that returns data.
    """
    import datetime
    import time
    if from_date is None:
        from_date = (datetime.date.today() - datetime.timedelta(days=365)).isoformat()
    key = (analyst_ticker.upper(), from_date)
    hit = _HISTORY_CACHE.get(key)
    now = time.monotonic()
    if hit is not None and hit[1] > now:
        return hit[0]

    today = datetime.date.today().isoformat()
    points = _load_points(analyst_ticker, from_date, today)
    if not points:
        for candidate in _resolve_candidates(analyst_ticker, isin)[:3]:
            points = _load_points(candidate, from_date, today)
            if points:
                logger.info("resolved %s -> %s for price history", analyst_ticker, candidate)
                break

    _HISTORY_CACHE[key] = (points, now + _HISTORY_TTL_S)
    return points
