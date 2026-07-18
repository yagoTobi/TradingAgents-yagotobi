"""In-process, stance-aware wallet cross-reference (cockpit M3 T6).

Cross-references each ``report_tickers`` row (a ticker a creator mentioned in a
video summary) against the user's IBKR holdings, and persists ``held`` +
``matched_symbol`` + ``cross_ref_status`` back onto the row. The creator's
``stance`` is left untouched, so "you hold X; creator is bearish on X" stays
expressible (both ``held`` and ``stance`` present on the same row).

Design (deliberately mirrors the web-safe portfolio helpers):

- **In-process, injected provider (never self-HTTP).** The holdings are read
  through an injected ``portfolio_provider`` callable. The production default
  (:func:`default_portfolio_provider`) calls
  ``build_portfolio_payload(resolve_account_web())`` DIRECTLY, in-process — it
  NEVER issues an HTTP request to ``/api/portfolio``. Tests inject a fake
  callable returning a canned positions payload.

- **Bounded, never-crashing read.** The provider call runs under a bounded
  timeout. On *any* failure — the provider raises, times out, returns
  ``None``/non-dict, or returns a payload flagged with a truthy ``error`` — the
  affected rows get ``cross_ref_status='unavailable'`` and are **not** marked
  held. It never propagates an exception.

- **Three persisted statuses** (matching ``news_store.CROSS_REF_STATUSES``):

  =============  ==========================================================
  ``ok``         holdings readable & fresh. ``held``/``matched_symbol`` set
                 from the normalized match; a genuinely-empty-but-readable
                 portfolio is ``ok`` with ``held=false``.
  ``stale``      holdings readable but known-stale — either the payload has a
                 truthy ``stale`` flag, or its ``as_of_date`` is older than
                 ``stale_after_days`` (default :data:`DEFAULT_STALE_AFTER_DAYS`)
                 relative to ``now`` (default today). Matches are still
                 computed from the stale snapshot, just flagged ``stale``.
  ``unavailable``holdings could not be read (raise/timeout/None/``error``).
                 ``held=false``, ``matched_symbol=NULL``.
  =============  ==========================================================

- **Pinned normalization, shared with M2.** :func:`normalize_symbol` reuses
  ``web.backend.portfolio._EXCHANGE_SUFFIX`` as the single source of truth for
  exchange-suffix stripping, and holdings that omit ``analyst_ticker`` derive it
  via ``map_analyst_ticker`` — so cross-ref never re-implements the M2 mapping
  divergently. Normalization: uppercase, strip a leading ``$`` cashtag, strip a
  known exchange suffix (``.DE``/``.AS``/``.L``/``.PA``/``.MI``/``.SW``), then
  drop ``.``/``-``/space/``/`` so ``BRK.B`` == ``BRK-B`` == ``BRK B``.
  ``ticker_unverified`` rows still attempt a normalized match; the flag is
  preserved on the row (cross-ref never clears the "verify ticker" caveat).

- **Re-run is cross-ref only.** :func:`rerun_cross_reference` re-reads holdings
  ONCE and re-applies the match to every (or a given set of) video's report
  tickers. It never re-summarizes. It is idempotent: same holdings -> same
  ``held``/``matched_symbol``/``cross_ref_status``.

This module imports the M2 helpers lazily (inside a cached accessor / the
provider wrapper) so importing it stays light and free of ``web.backend`` /
``yfinance`` import-time side effects until a cross-ref actually runs.
"""

from __future__ import annotations

import datetime
import functools
import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from tradingagents.storage import news_store

logger = logging.getLogger(__name__)

# Bound a single holdings read; a slow/hanging provider past this is treated as
# 'unavailable' rather than blocking the digest pipeline.
DEFAULT_PROVIDER_TIMEOUT_S = 10.0

# A readable snapshot whose as_of_date is older than this many calendar days
# (relative to `now`) is classified 'stale'. Chosen conservatively: a portfolio
# more than a few days old may have drifted from the creator's world.
DEFAULT_STALE_AFTER_DAYS = 4

# Characters dropped when canonicalizing share-class / separator forms so
# BRK.B == BRK-B == BRK B == BRK/B all collapse to BRKB.
_STRIP_SEPARATORS = (".", "-", " ", "/")


ProviderResult = dict
PortfolioProvider = Callable[[], ProviderResult]


# ---------- M2 helper reuse (lazy, cached) ----------


@functools.lru_cache(maxsize=1)
def _m2_helpers():
    """Return ``(map_analyst_ticker, known_exchange_suffixes)`` from the M2 module.

    Imported lazily so this module stays importable (and light) until a
    cross-ref actually runs. ``_EXCHANGE_SUFFIX`` is the single source of truth
    for exchange-suffix routing — we derive the strip set from it rather than
    hand-maintaining a divergent copy. Suffixes are ordered longest-first so a
    3-char suffix is tried before ``.L``.
    """
    from web.backend.portfolio import _EXCHANGE_SUFFIX, map_analyst_ticker

    suffixes = tuple(
        sorted({s for s in _EXCHANGE_SUFFIX.values() if s}, key=len, reverse=True)
    )
    return map_analyst_ticker, suffixes


def normalize_symbol(raw: str | None) -> str:
    """Canonicalize a ticker for cross-ref matching (pinned, shares M2's suffixes).

    Steps (order matters): uppercase & trim, strip a leading ``$`` cashtag,
    strip one known exchange suffix sourced from
    ``web.backend.portfolio._EXCHANGE_SUFFIX``, then drop ``.``/``-``/space/``/``
    so share-class and separator variants collapse. Returns ``""`` for empty /
    ``None`` input. Purely syntactic — no network, no side effects.
    """
    if not raw or not str(raw).strip():
        return ""
    s = str(raw).strip().upper().lstrip("$").strip()
    if not s:
        return ""
    _, suffixes = _m2_helpers()
    for suffix in suffixes:
        if s.endswith(suffix) and len(s) > len(suffix):
            s = s[: -len(suffix)]
            break
    for ch in _STRIP_SEPARATORS:
        s = s.replace(ch, "")
    return s


# ---------- default in-process provider (NO self-HTTP) ----------


def default_portfolio_provider() -> ProviderResult:
    """Read holdings IN-PROCESS: ``build_portfolio_payload(resolve_account_web())``.

    Calls the shared portfolio service directly — it does NOT make an HTTP
    request to ``/api/portfolio``. Imported lazily to avoid ``web.backend`` /
    ``yfinance`` import-time cost at module load.
    """
    from web.backend.portfolio import build_portfolio_payload, resolve_account_web

    return build_portfolio_payload(resolve_account_web())


# ---------- holdings read + classification ----------


@dataclass(frozen=True)
class CrossRefOutcome:
    """Result of one holdings read: a status plus a normalized-key -> matched_symbol index.

    ``index`` is empty for the ``unavailable`` status (nothing to match against).
    """

    status: str
    index: dict[str, str]


def _call_with_timeout(fn: PortfolioProvider, timeout_s: float | None) -> ProviderResult:
    """Run ``fn`` under a bounded timeout; raise on timeout or provider error.

    A non-positive / ``None`` timeout means "no bound" (call inline). Otherwise
    the call runs on a short-lived worker; if it overruns, we abandon it
    (``shutdown(wait=False)`` — never block on a straggler) and the
    ``TimeoutError`` propagates to the caller, which maps it to 'unavailable'.
    """
    if timeout_s is None or timeout_s <= 0:
        return fn()
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        future = executor.submit(fn)
        return future.result(timeout=timeout_s)
    finally:
        executor.shutdown(wait=False)


def _index_positions(positions) -> dict[str, str]:
    """Build ``{normalized_key: matched_symbol}`` from a positions list.

    Each holding contributes keys from BOTH its ``symbol`` and ``analyst_ticker``
    (they converge after suffix stripping, but indexing both is robust). When a
    holding omits ``analyst_ticker`` it is derived via ``map_analyst_ticker``
    (M2 reuse). ``matched_symbol`` is the yfinance-canonical ``analyst_ticker``
    when available, else the raw ``symbol``. First writer wins on key collision.
    """
    map_analyst_ticker, _ = _m2_helpers()
    index: dict[str, str] = {}
    if not isinstance(positions, list):
        return index
    for p in positions:
        if not isinstance(p, dict):
            continue
        symbol = p.get("symbol")
        analyst_ticker = p.get("analyst_ticker")
        if not analyst_ticker and symbol:
            analyst_ticker = map_analyst_ticker(symbol, p.get("listing_exchange"))[0]
        matched_symbol = analyst_ticker or symbol
        if not matched_symbol:
            continue
        for candidate in (symbol, analyst_ticker):
            key = normalize_symbol(candidate)
            if key:
                index.setdefault(key, matched_symbol)
    return index


def _is_stale(payload: dict, now, stale_after_days: int | None) -> bool:
    """True when a readable payload is known-stale (explicit flag or age threshold)."""
    if payload.get("stale"):
        return True
    as_of = payload.get("as_of_date")
    if not as_of or stale_after_days is None:
        return False
    try:
        as_of_date = datetime.date.fromisoformat(str(as_of)[:10])
    except ValueError:
        return False
    ref = now or datetime.date.today()
    if isinstance(ref, datetime.datetime):
        ref = ref.date()
    return (ref - as_of_date).days > stale_after_days


def _read_holdings(
    portfolio_provider: PortfolioProvider,
    timeout_s: float | None,
    now,
    stale_after_days: int | None,
) -> CrossRefOutcome:
    """Read holdings via the injected provider and classify ok/stale/unavailable.

    NEVER raises: every failure path degrades to an ``unavailable`` outcome.
    """
    try:
        payload = _call_with_timeout(portfolio_provider, timeout_s)
    except Exception as exc:  # provider raised OR timed out — degrade, never crash.
        logger.warning("wallet cross-ref: holdings read failed: %s", exc)
        return CrossRefOutcome("unavailable", {})

    if not isinstance(payload, dict) or payload.get("error"):
        logger.warning("wallet cross-ref: holdings unreadable (bad/error payload)")
        return CrossRefOutcome("unavailable", {})

    index = _index_positions(payload.get("positions"))
    status = "stale" if _is_stale(payload, now, stale_after_days) else "ok"
    return CrossRefOutcome(status, index)


# ---------- match + persist ----------


def _match_ticker(ticker: str, outcome: CrossRefOutcome) -> tuple[bool, str | None, str]:
    """Return ``(held, matched_symbol, cross_ref_status)`` for one report ticker."""
    if outcome.status == "unavailable":
        return False, None, "unavailable"
    key = normalize_symbol(ticker)
    matched = outcome.index.get(key) if key else None
    if matched is None:
        return False, None, outcome.status
    return True, matched, outcome.status


def _to_bool(value) -> bool | None:
    """SQLite 0/1/NULL -> Python bool/None (for round-tripping preserved flags)."""
    return None if value is None else bool(value)


def _apply_outcome(conn, video_id: str, outcome: CrossRefOutcome) -> list[dict]:
    """Apply a holdings outcome to every report ticker of one video; persist rows.

    Preserves ``stance`` and ``ticker_unverified`` unchanged (the upsert replaces
    the whole row, so they are read back and re-written). Returns the refreshed
    rows.
    """
    for row in news_store.list_report_tickers(conn, video_id):
        held, matched_symbol, status = _match_ticker(row["ticker"], outcome)
        news_store.upsert_report_ticker(
            conn,
            video_id=video_id,
            ticker=row["ticker"],
            ticker_unverified=_to_bool(row["ticker_unverified"]),
            stance=row["stance"],
            held=held,
            matched_symbol=matched_symbol,
            cross_ref_status=status,
        )
    return news_store.list_report_tickers(conn, video_id)


def cross_reference_report_tickers(
    conn,
    video_id: str,
    *,
    portfolio_provider: PortfolioProvider = default_portfolio_provider,
    timeout_s: float | None = DEFAULT_PROVIDER_TIMEOUT_S,
    now=None,
    stale_after_days: int | None = DEFAULT_STALE_AFTER_DAYS,
) -> list[dict]:
    """Cross-reference one video's report tickers against holdings and persist.

    Reads holdings once through the injected ``portfolio_provider`` (default:
    the in-process :func:`default_portfolio_provider`), then sets ``held`` +
    ``matched_symbol`` + ``cross_ref_status`` on each row. Never raises on a
    holdings-read failure — the rows get ``cross_ref_status='unavailable'``
    instead. Returns the refreshed rows.
    """
    outcome = _read_holdings(portfolio_provider, timeout_s, now, stale_after_days)
    return _apply_outcome(conn, video_id, outcome)


def _all_video_ids(conn) -> list[str]:
    """Every video_id in the store (paged, so it is not capped at one page)."""
    ids: list[str] = []
    page = 500
    offset = 0
    while True:
        batch = news_store.list_videos(conn, limit=page, offset=offset)
        if not batch:
            break
        ids.extend(v["video_id"] for v in batch)
        if len(batch) < page:
            break
        offset += page
    return ids


def _summarize(rows: list[dict]) -> dict:
    """Per-video counts: total rows, held count, and status distribution."""
    statuses: dict[str, int] = {}
    held = 0
    for r in rows:
        statuses[r["cross_ref_status"]] = statuses.get(r["cross_ref_status"], 0) + 1
        if r["held"]:
            held += 1
    return {"total": len(rows), "held": held, "statuses": statuses}


def rerun_cross_reference(
    conn,
    *,
    video_ids: list[str] | None = None,
    portfolio_provider: PortfolioProvider = default_portfolio_provider,
    timeout_s: float | None = DEFAULT_PROVIDER_TIMEOUT_S,
    now=None,
    stale_after_days: int | None = DEFAULT_STALE_AFTER_DAYS,
) -> dict:
    """Re-run the cross-ref (ONLY) for all videos, or a given set, on holdings change.

    Reads holdings ONCE and applies the same outcome to every target video, so
    the whole re-run sees a consistent snapshot. Does NOT re-summarize. Idempotent:
    re-running with unchanged holdings yields identical rows. Returns a
    ``{video_id: {total, held, statuses}}`` summary.
    """
    outcome = _read_holdings(portfolio_provider, timeout_s, now, stale_after_days)
    targets = video_ids if video_ids is not None else _all_video_ids(conn)
    summary: dict[str, dict] = {}
    for vid in targets:
        rows = _apply_outcome(conn, vid, outcome)
        summary[vid] = _summarize(rows)
    return summary
