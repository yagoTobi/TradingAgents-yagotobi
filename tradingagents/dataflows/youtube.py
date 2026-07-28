"""YouTube analyst-channel ingest for the news/digest plane (cockpit M3).

Polls each committed channel's public Atom feed
(``https://www.youtube.com/feeds/videos.xml?channel_id=<UC id>``) with
``feedparser`` and upserts any *new* videos into ``news.db`` (via
:mod:`tradingagents.storage.news_store`), leaving them ``transcript_status =
'pending'`` for Task 3 to transcribe. Only genuinely-new ``video_id``\\ s are
written: an already-ingested row is skipped so a re-poll never clobbers a
transcript that a later stage already fetched.

Channel config is COMMITTED (``news/youtube_channels.yaml``) — the four
production channels are never resolved from a handle at build- or run-time.
``resolve_channel_id(handle)`` exists only to look up the ``UC…`` id for a
*future* addition (paste the result into the yaml); it is deliberately not
wired into the poll loop.

HTTP house style follows :mod:`tradingagents.dataflows.reddit`: an identified
User-Agent, a ~10s timeout, and a single ``Retry-After``-aware backoff on a
``429``. It differs on one point by design: a hard feed failure (``404``,
network error, or a malformed/``bozo`` feed) is SURFACED — ``poll_channel``
raises :class:`YouTubeFeedError` and ``ingest_channels`` records it per channel
— rather than silently degrading to an empty result. A vanished channel is a
config problem we want to see, not swallow.
"""

from __future__ import annotations

import logging
import os
import re
import socket
import time
from pathlib import Path
from urllib.request import Request, urlopen

import feedparser
import yaml

from tradingagents.storage import news_store

logger = logging.getLogger(__name__)

# Identified User-Agent (mirrors reddit.py) so YouTube serves us a real page /
# feed rather than blocking an anonymous token.
_UA = "tradingagents/0.2 (+https://github.com/TauricResearch/TradingAgents)"

_FEED_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
_CHANNEL_PAGE_URL = "https://www.youtube.com/@{handle}"

_DEFAULT_TIMEOUT = 10.0
_DEFAULT_BACKOFF = 5.0  # seconds, when a 429 carries no Retry-After

# A YouTube channel id is the literal "UC" followed by 22 url-safe base64 chars.
_UC_ID = r"UC[0-9A-Za-z_-]{22}"
_VIDEO_ID = r"[0-9A-Za-z_-]{11}"

# resolve_channel_id looks for the UC id in any of the places a channel page
# surfaces it; the first hit wins.
_CHANNEL_ID_PATTERNS = (
    re.compile(rf'"channelId":"({_UC_ID})"'),
    re.compile(rf'https?://www\.youtube\.com/channel/({_UC_ID})'),
    re.compile(rf'<meta[^>]+itemprop="channelId"[^>]+content="({_UC_ID})"'),
)

_YT_VIDEO_URN = re.compile(rf'yt:video:({_VIDEO_ID})')
_WATCH_V = re.compile(rf'[?&]v=({_VIDEO_ID})')


class YouTubeFeedError(RuntimeError):
    """A channel feed could not be fetched or parsed (404 / network / malformed).

    Raised instead of returning 0 so a vanished or renamed channel surfaces as a
    visible error rather than a silently-empty poll.
    """


class YouTubeResolveError(RuntimeError):
    """A ``@handle`` could not be resolved to a ``UC…`` channel id."""


# ---------- committed channel config ----------


def _channels_yaml_path() -> Path:
    """Path to the committed channel config.

    Defaults to ``<repo>/news/youtube_channels.yaml`` (this module lives at
    ``<repo>/tradingagents/dataflows/youtube.py``). Overridable via
    ``TRADINGAGENTS_YOUTUBE_CHANNELS_PATH`` for tests / alternate deployments.
    """
    override = os.environ.get("TRADINGAGENTS_YOUTUBE_CHANNELS_PATH")
    if override:
        return Path(override).expanduser()
    return Path(__file__).resolve().parents[2] / "news" / "youtube_channels.yaml"


def load_channels(path: Path | None = None) -> list[dict]:
    """Load the committed channel list from ``youtube_channels.yaml``.

    Returns a list of ``{"channel_id", "name", "lang"}`` dicts. No live handle
    resolution happens here — the ids are read verbatim from committed config.
    """
    path = Path(path) if path is not None else _channels_yaml_path()
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    channels = (data or {}).get("channels")
    if not isinstance(channels, list) or not channels:
        raise ValueError(f"no channels found in {path}")
    return channels


def channel_name_map(path: Path | None = None) -> dict[str, str]:
    """Return a ``{channel_id: name}`` lookup from the committed channel config.

    Read-side fallback for callers (e.g. the digest API) that need a
    human-readable channel name but only have a ``videos``/``analyst_views``
    row whose ``channel_name`` column is ``NULL`` — which happens for any row
    ingested before a ``name`` was added to ``youtube_channels.yaml``, since
    :func:`poll_channel` never rewrites an already-ingested video's metadata.
    Returns ``{}`` (never raises) if the config is missing or empty, so a
    lookup miss degrades to the caller's own ``channel_id`` fallback.
    """
    try:
        channels = load_channels(path)
    except (FileNotFoundError, ValueError):
        return {}
    return {c["channel_id"]: c["name"] for c in channels if c.get("name")}


# ---------- feed polling ----------


def _parse_feed(url: str, timeout: float):
    """Fetch + parse a feed URL with feedparser under an identified UA.

    feedparser has no timeout parameter, so we bound the underlying socket for
    the duration of the call and restore the prior default afterwards.
    """
    prior = socket.getdefaulttimeout()
    socket.setdefaulttimeout(timeout)
    try:
        return feedparser.parse(url, agent=_UA)
    finally:
        socket.setdefaulttimeout(prior)


def _retry_after_seconds(parsed) -> float | None:
    """Seconds to wait from a 429's ``Retry-After`` header, capped at 30s."""
    headers = parsed.get("headers") or {}
    val = headers.get("retry-after") or headers.get("Retry-After")
    try:
        return min(float(val), 30.0) if val is not None else None
    except (ValueError, TypeError):
        return None


def _video_id_from_entry(entry) -> str | None:
    """Best-effort ``video_id`` when feedparser did not expose ``yt_videoid``.

    Parses the Atom ``<id>`` (``yt:video:<id>``) first, then the ``watch?v=``
    link as a fallback.
    """
    match = _YT_VIDEO_URN.search(entry.get("id") or "")
    if match:
        return match.group(1)
    match = _WATCH_V.search(entry.get("link") or "")
    if match:
        return match.group(1)
    return None


def poll_channel(
    conn,
    *,
    channel_id: str,
    channel_name: str | None = None,
    lang: str | None = None,
    timeout: float = _DEFAULT_TIMEOUT,
    _retry: bool = True,
) -> int:
    """Poll one channel's Atom feed and upsert new videos; return the new count.

    Only ``video_id``\\ s not already present are written (as
    ``transcript_status='pending'``), so an existing row's transcript fields are
    never overwritten. A ``404`` / network error / malformed (``bozo``) feed
    raises :class:`YouTubeFeedError`; a ``429`` backs off once (honouring
    ``Retry-After``) before retrying.
    """
    url = _FEED_URL.format(channel_id=channel_id)
    parsed = _parse_feed(url, timeout)
    status = parsed.get("status")

    if status == 429 and _retry:
        wait = _retry_after_seconds(parsed)
        wait = _DEFAULT_BACKOFF if wait is None else wait
        logger.warning(
            "YouTube feed 429 for %s — backing off %.1fs then retrying once",
            channel_id, wait,
        )
        time.sleep(wait)
        return poll_channel(
            conn,
            channel_id=channel_id,
            channel_name=channel_name,
            lang=lang,
            timeout=timeout,
            _retry=False,
        )

    if status is not None and status >= 400:
        raise YouTubeFeedError(
            f"YouTube feed for {channel_id} returned HTTP {status}"
        )
    if parsed.get("bozo"):
        raise YouTubeFeedError(
            f"YouTube feed for {channel_id} is malformed: {parsed.get('bozo_exception')}"
        )

    added = 0
    for entry in parsed.get("entries", []):
        video_id = entry.get("yt_videoid") or _video_id_from_entry(entry)
        if not video_id:
            logger.warning("skipping %s entry with no resolvable video_id", channel_id)
            continue
        if news_store.get_video(conn, video_id) is not None:
            continue  # already ingested — do not clobber its transcript fields
        news_store.upsert_video(
            conn,
            video_id=video_id,
            channel_id=channel_id,
            channel_name=channel_name,
            lang=lang,
            title=entry.get("title"),
            published_at=entry.get("published"),
            url=entry.get("link"),
            transcript_status="pending",
        )
        added += 1
    return added


def ingest_channels(
    conn,
    channels: list[dict] | None = None,
    *,
    timeout: float = _DEFAULT_TIMEOUT,
) -> dict:
    """Poll every configured channel, upserting new videos across all of them.

    Defaults to the committed channels from :func:`load_channels`. Returns
    ``{"added", "per_channel", "errors"}``. A channel whose feed fails is
    RECORDED in ``errors`` (surfaced to the caller) — the sweep continues so one
    dead channel does not blank the rest, but the failure is never silently
    dropped.
    """
    channels = channels if channels is not None else load_channels()
    result: dict = {"added": 0, "per_channel": {}, "errors": {}}
    for channel in channels:
        channel_id = channel["channel_id"]
        try:
            count = poll_channel(
                conn,
                channel_id=channel_id,
                channel_name=channel.get("name"),
                lang=channel.get("lang"),
                timeout=timeout,
            )
        except YouTubeFeedError as exc:
            logger.warning("YouTube ingest failed for %s: %s", channel_id, exc)
            result["errors"][channel_id] = str(exc)
            continue
        result["per_channel"][channel_id] = count
        result["added"] += count
    return result


# ---------- handle -> UC id resolver (FUTURE additions only; not in the poll loop) ----------


def _fetch_html(url: str, *, timeout: float = _DEFAULT_TIMEOUT) -> str:
    """Fetch a page as text under the identified UA (isolated for testability)."""
    req = Request(url, headers={"User-Agent": _UA})
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed https host)
        return resp.read().decode("utf-8", errors="replace")


def _extract_channel_id(html: str) -> str | None:
    """Extract the first ``UC…`` channel id found in a channel page's HTML."""
    for pattern in _CHANNEL_ID_PATTERNS:
        match = pattern.search(html)
        if match:
            return match.group(1)
    return None


def resolve_channel_id(handle: str, *, timeout: float = _DEFAULT_TIMEOUT) -> str:
    """Resolve a ``@handle`` to its ``UC…`` channel id (for FUTURE additions).

    Fetches the channel page and scrapes the id out of the embedded metadata.
    Intended as a one-off lookup helper — paste the returned id into
    ``youtube_channels.yaml``; do NOT call this on the ingest path. Raises
    :class:`YouTubeResolveError` if no id can be found.
    """
    handle = handle.lstrip("@")
    html = _fetch_html(_CHANNEL_PAGE_URL.format(handle=handle), timeout=timeout)
    channel_id = _extract_channel_id(html)
    if not channel_id:
        raise YouTubeResolveError(f"could not resolve channel id for @{handle}")
    return channel_id
