"""ToS-safe, derived-only Dataroma ingestion for the cockpit M3 digest plane.

Dataroma aggregates quarterly 13F filings of tracked "superinvestors". Its
Terms of Service forbid republishing the scraped dataset, so this module is
built around ONE non-negotiable invariant — a hard **transform boundary**:

    Raw HTML, raw table rows, tickers, holding weights, and share counts are
    parsed ONLY inside private helpers. The single type that crosses the
    boundary — returned to callers, persisted, put in an API payload, or
    logged — is :class:`DataromaDerived`, whose ``derived_summary`` is a short
    *qualitative* sentence plus an aggregate ``count`` int. No raw values ever
    leave.

Design:

- **RSS as a trigger only.** :func:`refresh_dataroma` may consult the Dataroma
  RSS feed to decide *whether something changed and a re-scrape is worthwhile*.
  Nothing from the feed is ever stored or logged — it is a signal, not data.
- **Polite, TTL-cached scrape.** A per-``kind``/per-investor TTL
  (:data:`DATAROMA_TTL_SECONDS`) gates fetches off the most recent
  ``last_checked_at`` so we never hammer the site. The clock is injected for
  deterministic tests.
- **Derived qualitative summaries only**, tagged with the quarterly-lag caveat
  (:data:`QUARTERLY_LAG_NOTE`): 13F data is lagged ~45–135 days.
- **Logging rule.** Every log line carries ONLY identifiers — ``kind``,
  ``investor_code``, ``as_of``, ``count`` — never scraped values, raw rows, or
  HTML. Fetch failures log only the exception *type*.

HTTP house style matches :mod:`tradingagents.dataflows.reddit` /
:mod:`tradingagents.dataflows.stocktwits`: stdlib ``urllib`` with an identified
User-Agent, a bounded timeout, and graceful degradation (returns ``None`` /
``[]`` rather than raising) on ``OSError`` / ``HTTPException``.
"""

from __future__ import annotations

import datetime
import http.client
import logging
import re
import sqlite3
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

from tradingagents.storage.news_store import (
    AGG_INVESTOR_CODE,
    DATAROMA_KINDS,
    list_dataroma_snapshots,
    upsert_dataroma_activity,
    upsert_dataroma_snapshot,
)

logger = logging.getLogger(__name__)

# Identified UA (same etiquette as the reddit/stocktwits fetchers).
_UA = "tradingagents/0.2 (+https://github.com/TauricResearch/TradingAgents)"
_TIMEOUT = 20.0

_HOME_URL = "https://www.dataroma.com/m/home.php"
_INVESTOR_URL = "https://www.dataroma.com/m/holdings.php?m={code}"
_RSS_URL = "https://feeds.feedburner.com/dataroma"

# 13F filings are disclosed quarterly and lagged 45–135 days, so Dataroma always
# reflects PRIOR-quarter positioning. Baked into every derived summary.
QUARTERLY_LAG_NOTE = (
    "Note: Dataroma is quarterly 13F-derived and lagged roughly 45–135 days, so it "
    "reflects prior-quarter positioning, not current holdings."
)

# Don't re-scrape a target seen within this window (polite; ToS-friendly).
DATAROMA_TTL_SECONDS = 6 * 3600

# Starter superinvestor codes to track per-investor.
STARTER_INVESTORS = ("BRK", "SAM", "PI", "FS")

# Aggregate (home.php) kinds = every DATAROMA_KIND except the per-investor one.
_AGG_KINDS = tuple(k for k in DATAROMA_KINDS if k != "investor")

_AGG_SUMMARY_TEMPLATES = {
    "most_bought": (
        "Most-bought this quarter: {count} name(s) saw broad net buying across "
        "tracked superinvestors."
    ),
    "most_sold": (
        "Most-sold this quarter: {count} name(s) were trimmed or exited across "
        "tracked superinvestors."
    ),
    "big_bets": (
        "Big bets this quarter: {count} high-conviction concentrated position(s) "
        "stood out across tracked superinvestors."
    ),
    "top_owned": (
        "Top-owned overall: {count} name(s) anchor the tracked superinvestor "
        "universe by breadth of ownership."
    ),
}


@dataclass(frozen=True)
class DataromaDerived:
    """The ONLY type allowed to cross the transform boundary.

    Every field is allowlisted and derived: ``derived_summary`` is a qualitative
    sentence + the aggregate ``count``; there are deliberately no fields for
    tickers, weights, or raw rows.
    """

    kind: str
    investor_code: str
    derived_summary: str
    count: int
    source_url: str
    as_of: str


@dataclass(frozen=True)
class DataromaActivity:
    """Normalized manager activity discovered from Dataroma's public RSS feed."""

    guid: str
    manager_code: str
    manager_name: str
    filing_quarter: str | None
    published_at: str | None
    source_url: str
    actions: dict[str, list[str]]


# ======================================================================
# RAW parsing — everything below is INTERNAL. Its output (tickers, weights,
# share counts, HTML) must never be returned, persisted, or logged.
# ======================================================================


class _TableExtractor(HTMLParser):
    """Extract table rows grouped by the enclosing ``<table id=...>``.

    Produces RAW intermediate structures (cell text incl. tickers/weights). This
    output is consumed only by the transform helpers, which emit counts and
    discard the raw content — it never crosses the boundary.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: dict[str, list[dict]] = {}
        self._table_id: str | None = None
        self._rows: list[dict] | None = None
        self._cells: list[str] | None = None
        self._row_has_td: bool = False
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._table_id = dict(attrs).get("id") or f"_anon_{len(self.tables)}"
            self._rows = []
        elif tag == "tr" and self._rows is not None:
            self._cells = []
            self._row_has_td = False
        elif tag in ("td", "th") and self._cells is not None:
            self._cell = []
            if tag == "td":
                self._row_has_td = True

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            self._cells.append("".join(self._cell).strip())
            self._cell = None
        elif tag == "tr" and self._cells is not None:
            # A "data" row has >=1 <td> (header rows are pure <th>).
            self._rows.append({"is_data": self._row_has_td, "cells": self._cells})
            self._cells = None
            self._row_has_td = False
        elif tag == "table" and self._rows is not None:
            self.tables[self._table_id or f"_anon_{len(self.tables)}"] = self._rows
            self._table_id = None
            self._rows = None


def _count_data_rows(rows: list[dict]) -> int:
    return sum(1 for r in rows if r.get("is_data"))


def _parse_aggregates(html_text: str) -> dict[str, list[dict]]:
    """RAW parse of home.php into ``{kind: rows}`` for known aggregate kinds."""
    ex = _TableExtractor()
    ex.feed(html_text)
    return {k: ex.tables[k] for k in _AGG_KINDS if k in ex.tables}


def _parse_investor(html_text: str) -> list[dict]:
    """RAW parse of a holdings page: prefer the ``holdings`` table, else the
    largest table by data-row count."""
    ex = _TableExtractor()
    ex.feed(html_text)
    if "holdings" in ex.tables:
        return ex.tables["holdings"]
    best: list[dict] = []
    best_n = -1
    for rows in ex.tables.values():
        n = _count_data_rows(rows)
        if n > best_n:
            best, best_n = rows, n
    return best


def _derive_summary(kind: str, count: int, *, investor_code: str | None = None) -> str:
    """Transform a raw row count into a qualitative, ToS-safe summary sentence."""
    if kind == "investor":
        base = (
            f"{investor_code} portfolio: {count} disclosed position(s) in the "
            f"latest quarterly 13F filing."
        )
    else:
        base = _AGG_SUMMARY_TEMPLATES[kind].format(count=count)
    return f"{base} {QUARTERLY_LAG_NOTE}"


# ======================================================================
# HTTP fetch (internal). Returns HTML text or None; never raises, never logs
# scraped content.
# ======================================================================


def _fetch_html(
    url: str,
    *,
    timeout: float = _TIMEOUT,
    fetch: Callable[[str], str | None] | None = None,
) -> str | None:
    """Fetch a Dataroma page as HTML text, or ``None`` on any failure.

    ``fetch`` (test injection) takes precedence over the network. Failures log
    ONLY the exception *type* — never a response body, URL body, or snippet — so
    no scraped content can leak into logs.
    """
    if fetch is not None:
        try:
            return fetch(url)
        except (OSError, http.client.HTTPException, ValueError) as exc:
            logger.warning("dataroma fetch failed [%s]", type(exc).__name__)
            return None
    req = Request(url, headers={"User-Agent": _UA})
    try:
        with urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except (OSError, http.client.HTTPException) as exc:
        logger.warning("dataroma fetch failed [%s]", type(exc).__name__)
        return None


# ======================================================================
# TRANSFORM BOUNDARY — the only functions that emit DataromaDerived. Raw rows
# are parsed above and discarded here; only counts + templated text leave.
# ======================================================================


def scrape_aggregates(
    *,
    as_of: str,
    fetch: Callable[[str], str | None] | None = None,
    timeout: float = _TIMEOUT,
) -> list[DataromaDerived]:
    """Fetch + parse home.php and return derived aggregate snapshots (DTOs only)."""
    html_text = _fetch_html(_HOME_URL, timeout=timeout, fetch=fetch)
    if not html_text:
        return []
    raw_tables = _parse_aggregates(html_text)  # RAW — internal only
    out: list[DataromaDerived] = []
    for kind in _AGG_KINDS:
        if kind not in raw_tables:
            continue
        count = _count_data_rows(raw_tables[kind])
        out.append(
            DataromaDerived(
                kind=kind,
                investor_code=AGG_INVESTOR_CODE,
                derived_summary=_derive_summary(kind, count),
                count=count,
                source_url=_HOME_URL,
                as_of=as_of,
            )
        )
    return out


def scrape_investor(
    code: str,
    *,
    as_of: str,
    fetch: Callable[[str], str | None] | None = None,
    timeout: float = _TIMEOUT,
) -> list[DataromaDerived]:
    """Fetch + parse one investor's holdings page and return a derived snapshot."""
    url = _INVESTOR_URL.format(code=code)
    html_text = _fetch_html(url, timeout=timeout, fetch=fetch)
    if not html_text:
        return []
    raw_rows = _parse_investor(html_text)  # RAW — internal only
    count = _count_data_rows(raw_rows)
    return [
        DataromaDerived(
            kind="investor",
            investor_code=code,
            derived_summary=_derive_summary("investor", count, investor_code=code),
            count=count,
            source_url=url,
            as_of=as_of,
        )
    ]


def to_api_payload(derived: Iterable[DataromaDerived]) -> list[dict]:
    """Serialize DTOs for an API layer.

    Only the allowlisted :class:`DataromaDerived` fields are emitted — raw
    scraper structures cannot reach this boundary.
    """
    return [asdict(d) for d in derived]


# ======================================================================
# RSS activity discovery
# ======================================================================


_ACTION_LABELS = {
    "bought": "bought",
    "added to": "added",
    "reduced": "reduced",
    "sold out of": "sold",
}
_ACTION_PATTERN = re.compile(
    r"\b(Bought|Added\s+to|Reduced|Sold\s+out\s+of)\b\s*:?",
    re.IGNORECASE,
)
_SYMBOL_PATTERN = re.compile(r"\b[A-Z][A-Z0-9.-]{0,9}\b")
_SYMBOL_STOPWORDS = {
    "BOUGHT",
    "ADDED",
    "TO",
    "REDUCED",
    "SOLD",
    "OUT",
    "OF",
    "NEW",
    "PORTFOLIO",
    "ACTIVITY",
}


class _DescriptionTextParser(HTMLParser):
    """Flatten RSS description HTML while retaining action-group boundaries."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"br", "p", "li", "tr", "div"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"p", "li", "tr", "div"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def text(self) -> str:
        return " ".join("".join(self.parts).split())


def _parse_actions(description: str) -> dict[str, list[str]]:
    parser = _DescriptionTextParser()
    parser.feed(description)
    text = parser.text()
    matches = list(_ACTION_PATTERN.finditer(text))
    actions: dict[str, list[str]] = {}
    for index, match in enumerate(matches):
        label = " ".join(match.group(1).lower().split())
        action = _ACTION_LABELS[label]
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        segment = text[match.end():end]
        symbols: list[str] = []
        for symbol in _SYMBOL_PATTERN.findall(segment):
            if symbol in _SYMBOL_STOPWORDS or symbol in symbols:
                continue
            symbols.append(symbol)
        if symbols:
            actions[action] = symbols
    return actions


def _manager_code(link: str) -> str | None:
    values = parse_qs(urlparse(link).query).get("m")
    if not values:
        return None
    code = values[0].strip().upper()
    return code or None


def _quarter_from_guid(guid: str) -> str | None:
    match = re.search(r"#(\d{4})([1-4])(?:\D|$)", guid)
    if not match:
        return None
    return f"{match.group(1)}Q{match.group(2)}"


def _published_iso(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).astimezone(datetime.timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError):
        return value.strip() or None


def _child_text(item: ET.Element, *names: str) -> str:
    for name in names:
        node = item.find(name)
        if node is not None and node.text:
            return node.text.strip()
    return ""


def parse_activity_feed(content: str | bytes) -> list[DataromaActivity]:
    """Parse Dataroma RSS into normalized, deduplicable manager activity rows."""
    try:
        root = ET.fromstring(content)
    except (ET.ParseError, TypeError):
        return []

    entries = root.findall(".//item")
    if not entries:
        entries = root.findall(".//{http://www.w3.org/2005/Atom}entry")

    activity: list[DataromaActivity] = []
    for item in entries:
        link = _child_text(item, "link", "{http://www.w3.org/2005/Atom}link")
        guid = _child_text(item, "guid", "id", "{http://www.w3.org/2005/Atom}id")
        title = _child_text(item, "title", "{http://www.w3.org/2005/Atom}title")
        description = _child_text(
            item,
            "description",
            "{http://www.w3.org/2005/Atom}summary",
            "{http://www.w3.org/2005/Atom}content",
        )
        code = _manager_code(link)
        if not code or not guid:
            continue
        manager_name = re.sub(r"\s*\([^)]*\)\s*$", "", title).strip() or code
        actions = _parse_actions(description)
        if not actions:
            continue
        activity.append(
            DataromaActivity(
                guid=guid,
                manager_code=code,
                manager_name=manager_name,
                filing_quarter=_quarter_from_guid(guid),
                published_at=_published_iso(
                    _child_text(
                        item,
                        "pubDate",
                        "published",
                        "{http://www.w3.org/2005/Atom}published",
                        "{http://www.w3.org/2005/Atom}updated",
                    )
                ),
                source_url=link,
                actions=actions,
            )
        )
    return activity


def _fetch_rss(
    *,
    timeout: float = _TIMEOUT,
    fetch: Callable[[str], str | None] | None = None,
) -> str | None:
    if fetch is not None:
        try:
            return fetch(_RSS_URL)
        except (OSError, http.client.HTTPException, ValueError):
            return None
    req = Request(_RSS_URL, headers={"User-Agent": _UA})
    try:
        with urlopen(req, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="replace")
    except (OSError, http.client.HTTPException):
        return None


def refresh_dataroma_activity(
    conn: sqlite3.Connection,
    *,
    fetch: Callable[[str], str | None] | None = None,
    now: Callable[[], datetime.datetime] | None = None,
    timeout: float = _TIMEOUT,
) -> dict[str, int]:
    """Discover and persist public Dataroma manager activity from RSS."""
    content = _fetch_rss(timeout=timeout, fetch=fetch)
    if not content:
        return {"seen": 0, "stored": 0}
    rows = parse_activity_feed(content)
    fetched_at = _coerce_utc((now or _utcnow)()).isoformat()
    stored = 0
    for row in rows:
        stored += int(
            upsert_dataroma_activity(
                conn,
                guid=row.guid,
                manager_code=row.manager_code,
                manager_name=row.manager_name,
                filing_quarter=row.filing_quarter,
                published_at=row.published_at,
                source_url=row.source_url,
                actions=row.actions,
                fetched_at=fetched_at,
            )
        )
    return {"seen": len(rows), "stored": stored}


def _count_rss_entries(content) -> int:
    """Count feed entries. Returns a count only — never the entry content."""
    try:
        import feedparser
    except ImportError:
        feedparser = None
    if feedparser is not None:
        return len(feedparser.parse(content).entries)
    try:
        root = ET.fromstring(content)
    except (ET.ParseError, TypeError):
        return 0
    atom = "{http://www.w3.org/2005/Atom}entry"
    return len(root.findall(".//item")) + len(root.findall(f".//{atom}"))


def _rss_indicates_update(
    rss_fetch: Callable[[str], str | None],
    *,
    timeout: float = _TIMEOUT,
) -> bool:
    """Best-effort trigger: does the feed show any activity?

    Reads the feed ONLY to decide whether a scrape is worthwhile; persists and
    logs NOTHING from it (no titles, links, or entry text). On any error returns
    ``True`` so the TTL gate still governs the refresh (RSS never blocks it).
    """
    try:
        content = rss_fetch(_RSS_URL)
    except (OSError, http.client.HTTPException, ValueError):
        return True
    if not content:
        return True
    n = _count_rss_entries(content)
    logger.debug("dataroma rss entries=%d", n)  # count only — no raw content
    return n > 0


# ======================================================================
# TTL cache helpers
# ======================================================================


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _coerce_utc(dt: datetime.datetime) -> datetime.datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


def _parse_iso(value: str | None) -> datetime.datetime | None:
    if not value:
        return None
    try:
        return _coerce_utc(datetime.datetime.fromisoformat(value))
    except (ValueError, TypeError):
        return None


def _quarter_label(dt: datetime.datetime) -> str:
    return f"{dt.year}Q{(dt.month - 1) // 3 + 1}"


def _is_fresh(
    conn: sqlite3.Connection,
    *,
    now: datetime.datetime,
    ttl_seconds: float,
    kind: str | None = None,
    investor_code: str | None = None,
) -> bool:
    """True iff the most recent ``last_checked_at`` for the target is within TTL."""
    rows = list_dataroma_snapshots(conn, kind=kind, investor_code=investor_code)
    latest: datetime.datetime | None = None
    for r in rows:
        dt = _parse_iso(r.get("last_checked_at"))
        if dt is not None and (latest is None or dt > latest):
            latest = dt
    if latest is None:
        return False
    return (_coerce_utc(now) - latest).total_seconds() < ttl_seconds


def _persist(conn: sqlite3.Connection, d: DataromaDerived, *, last_checked_at: str) -> None:
    upsert_dataroma_snapshot(
        conn,
        kind=d.kind,
        as_of=d.as_of,
        investor_code=d.investor_code,
        derived_summary=d.derived_summary,
        source_url=d.source_url,
        last_checked_at=last_checked_at,
    )
    # Logging rule: identifiers + count ONLY.
    logger.info(
        "dataroma snapshot persisted kind=%s investor_code=%s as_of=%s count=%d",
        d.kind, d.investor_code, d.as_of, d.count,
    )


# ======================================================================
# Public orchestration
# ======================================================================


def refresh_dataroma(
    conn: sqlite3.Connection,
    *,
    investors: Iterable[str] = STARTER_INVESTORS,
    now: Callable[[], datetime.datetime] | None = None,
    ttl_seconds: float = DATAROMA_TTL_SECONDS,
    fetch: Callable[[str], str | None] | None = None,
    rss_fetch: Callable[[str], str | None] | None = None,
    timeout: float = _TIMEOUT,
) -> list[DataromaDerived]:
    """Refresh Dataroma aggregates + per-investor snapshots into ``news_store``.

    Flow per target (aggregates as one target, each investor as its own):

    1. **RSS trigger** — if ``rss_fetch`` is given, only proceed when the feed
       signals activity. Its raw rows are never persisted or logged. When no
       ``rss_fetch`` is given, the TTL alone governs.
    2. **TTL gate** — skip if the target's most recent ``last_checked_at`` is
       within ``ttl_seconds`` (polite; avoids hammering).
    3. **Scrape + transform + persist** — otherwise scrape, transform to
       :class:`DataromaDerived`, and upsert derived text only.

    ``now`` is an injected clock (callable returning a tz-aware datetime) so
    tests are deterministic. Returns the DTOs produced this run.
    """
    clock = now or _utcnow
    now_dt = clock()
    stamp = _coerce_utc(now_dt).isoformat()
    as_of = _quarter_label(now_dt)

    triggered = _rss_indicates_update(rss_fetch) if rss_fetch is not None else True

    produced: list[DataromaDerived] = []

    # ---- aggregates (investor_code == _AGG_) ----
    if triggered and not _is_fresh(
        conn, now=now_dt, ttl_seconds=ttl_seconds, investor_code=AGG_INVESTOR_CODE
    ):
        for d in scrape_aggregates(as_of=as_of, fetch=fetch, timeout=timeout):
            _persist(conn, d, last_checked_at=stamp)
            produced.append(d)
    else:
        logger.info("dataroma aggregates skipped (fresh/no-trigger) as_of=%s", as_of)

    # ---- per-investor snapshots ----
    for code in investors:
        if triggered and not _is_fresh(
            conn, now=now_dt, ttl_seconds=ttl_seconds, kind="investor", investor_code=code
        ):
            for d in scrape_investor(code, as_of=as_of, fetch=fetch, timeout=timeout):
                _persist(conn, d, last_checked_at=stamp)
                produced.append(d)
        else:
            logger.info(
                "dataroma investor skipped (fresh/no-trigger) investor_code=%s as_of=%s",
                code, as_of,
            )

    return produced
