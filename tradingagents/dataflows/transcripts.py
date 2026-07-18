"""Transcript fetch state machine for the news/digest plane (cockpit M3, Task 3).

Fetches YouTube transcripts for ingested videos that do not yet have an ``ok``
transcript, using the channel's language (``es`` for José Luis Cava, ``en`` for
the others — the value already carried on each video row by Task 2). Each fetch
sets ``transcript_type`` (``manual`` / ``auto`` from the fetched transcript's
``is_generated``) and drives a bounded retry / backoff / terminal-status policy
persisted on the ``videos`` row, so a sweep is resumable across process
restarts.

Retry policy (config-driven via ``default_config``; env ``TRADINGAGENTS_TRANSCRIPT_*``):

- ``rate_limited`` / ``transient_error`` — RETRYABLE. Persist ``next_retry_at =
  now + full_jitter(min(cap, base * 2**(attempt-1)))`` and defer to a later
  sweep (the backoff can be up to an hour — never slept in-process).
- ``blocked`` — retry exactly ONCE in-call (after a bounded backoff sleep), then
  terminal.
- ``no_captions`` / ``permanent_error`` — TERMINAL immediately, never retried.
- A still-retryable status that reaches ``max_attempts`` is forced terminal
  ``permanent_error``.

Every fetch attempt (including ``blocked``'s single retry) increments
``attempt_count``. A terminal transition sets ``next_retry_at = NULL``; a
retryable one stamps the next due time. A video is only fetched once
``now >= next_retry_at``.

Failure classification targets the ACTUAL ``youtube-transcript-api==1.2.4``
exception surface (verified against the installed package, NOT training data):
there is no ``TooManyRequests`` class — a raw HTTP 429 is raised as ``IpBlocked``
(a ``RequestBlocked`` subclass), and other HTTP failures are wrapped in
``YouTubeRequestFailed`` (which exposes only ``.reason``). ``rate_limited`` is
therefore derived from a ``YouTubeRequestFailed`` whose reason carries a 429 /
"Too Many Requests" marker; ``RequestBlocked``/``IpBlocked`` bot-detection
blocks map to ``blocked``.

Local-only by design: run this on a residential/local IP. There is no cloud
execution path — datacenter IPs are exactly what YouTube blocks, so a hosted
runner would classify most fetches as ``blocked``.

The clock, sleep, and jitter are INJECTED so the whole state machine is testable
against a fake clock with no real wall-clock and no real sleeping.
"""
from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from requests import Session
from youtube_transcript_api import (
    AgeRestricted,
    CouldNotRetrieveTranscript,
    FailedToCreateConsentCookie,
    InvalidVideoId,
    NoTranscriptFound,
    NotTranslatable,
    PoTokenRequired,
    RequestBlocked,
    TranscriptsDisabled,
    TranslationLanguageNotAvailable,
    VideoUnavailable,
    VideoUnplayable,
    YouTubeDataUnparsable,
    YouTubeRequestFailed,
    YouTubeTranscriptApi,
)

from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.storage import news_store

logger = logging.getLogger(__name__)

# Statuses a later sweep is allowed to (re)attempt. Terminal statuses (ok,
# no_captions, blocked, permanent_error) are never re-fetched.
_RETRYABLE_STATUSES = ("pending", "rate_limited", "transient_error")
_TERMINAL_NO_RETRY = ("no_captions", "permanent_error")

# A 429 in v1.2.4 reaches us as a YouTubeRequestFailed whose stringified
# HTTPError carries one of these markers -> rate_limited (retryable-with-backoff).
_RATE_LIMIT_MARKERS = ("429", "too many requests")

_PAGE = 500
_UNSET = object()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def classify_exception(exc: BaseException) -> str:
    """Map a fetch exception to a ``news_store.TRANSCRIPT_STATUSES`` value.

    Never raises — an unrecognized error is treated as retryable
    ``transient_error`` so a fetch failure is always classified, never a crash.
    """
    if isinstance(exc, (TranscriptsDisabled, NoTranscriptFound)):
        return "no_captions"
    if isinstance(exc, RequestBlocked):  # RequestBlocked and its IpBlocked subclass
        return "blocked"
    if isinstance(exc, YouTubeRequestFailed):
        reason = (getattr(exc, "reason", "") or "").lower()
        if any(marker in reason for marker in _RATE_LIMIT_MARKERS):
            return "rate_limited"
        return "transient_error"
    if isinstance(exc, (
        VideoUnavailable, VideoUnplayable, InvalidVideoId, AgeRestricted,
        NotTranslatable, TranslationLanguageNotAvailable, YouTubeDataUnparsable,
        PoTokenRequired, FailedToCreateConsentCookie,
    )):
        return "permanent_error"
    if isinstance(exc, CouldNotRetrieveTranscript):
        return "permanent_error"
    return "transient_error"


def compute_backoff(
    attempt: int,
    *,
    base: float,
    cap: float,
    jitter: Callable[[float, float], float],
) -> float:
    """Full-jitter exponential backoff: ``uniform(0, min(cap, base*2**(attempt-1)))``."""
    raw = min(float(cap), float(base) * (2 ** (attempt - 1)))
    return jitter(0.0, raw)


class _TimeoutSession(Session):
    """A requests Session that applies a default per-call timeout."""

    def __init__(self, timeout: float):
        super().__init__()
        self._timeout = timeout

    def request(self, *args: Any, **kwargs: Any):
        kwargs.setdefault("timeout", self._timeout)
        return super().request(*args, **kwargs)


def _default_api(timeout: float) -> YouTubeTranscriptApi:
    return YouTubeTranscriptApi(http_client=_TimeoutSession(timeout))


def _error_text(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"[:500]


def _try_fetch(api: Any, video_id: str, lang: str | None) -> tuple[str, str | None, str | None, str | None]:
    """One fetch attempt. Returns ``(status, transcript, transcript_type, last_error)``."""
    try:
        fetched = api.fetch(video_id, languages=[lang or "en"])
    except Exception as exc:
        return classify_exception(exc), None, None, _error_text(exc)
    text = " ".join(snippet.text for snippet in fetched)
    transcript_type = "auto" if getattr(fetched, "is_generated", False) else "manual"
    return "ok", text, transcript_type, None


def _persist(
    conn: Any,
    video: dict,
    *,
    transcript_status: str,
    attempt_count: int,
    next_retry_at: str | None,
    last_error: str | None,
    fetched_at: str | None,
    transcript: Any = _UNSET,
    transcript_type: Any = _UNSET,
) -> None:
    """Write transcript state back, round-tripping non-transcript fields.

    ``upsert_video`` is a full-row replace, so title / channel / url / lang /
    published_at are passed back from ``video`` to avoid clobbering them, and
    ``transcript`` / ``transcript_type`` are preserved on failure paths (only
    overwritten when explicitly supplied).
    """
    news_store.upsert_video(
        conn,
        video_id=video["video_id"],
        channel_id=video.get("channel_id"),
        channel_name=video.get("channel_name"),
        lang=video.get("lang"),
        title=video.get("title"),
        published_at=video.get("published_at"),
        url=video.get("url"),
        transcript=video.get("transcript") if transcript is _UNSET else transcript,
        transcript_type=(
            video.get("transcript_type") if transcript_type is _UNSET else transcript_type
        ),
        transcript_status=transcript_status,
        attempt_count=attempt_count,
        next_retry_at=next_retry_at,
        last_error=last_error,
        fetched_at=fetched_at,
    )


def _is_due(video: dict, now_value: datetime) -> bool:
    """A video is fetchable when it has no scheduled retry or that time has passed."""
    next_retry_at = video.get("next_retry_at")
    if not next_retry_at:
        return True
    try:
        return now_value >= datetime.fromisoformat(next_retry_at)
    except ValueError:
        return True


def _handle_blocked(
    conn: Any,
    video: dict,
    *,
    api: Any,
    attempt_count: int,
    now_iso: str,
    sleep: Callable[[float], None],
    jitter: Callable[[float, float], float],
    base: float,
    cap: float,
    max_attempts: int,
    first_error: str | None,
) -> str:
    if attempt_count < max_attempts:
        sleep(compute_backoff(attempt_count, base=base, cap=cap, jitter=jitter))
        attempt_count += 1
        status, text, transcript_type, err = _try_fetch(api, video["video_id"], video.get("lang"))
        if status == "ok":
            _persist(
                conn, video, transcript_status="ok", attempt_count=attempt_count,
                next_retry_at=None, last_error=None, fetched_at=now_iso,
                transcript=text, transcript_type=transcript_type,
            )
            return "ok"
        first_error = err or first_error
    _persist(
        conn, video, transcript_status="blocked", attempt_count=attempt_count,
        next_retry_at=None, last_error=first_error, fetched_at=now_iso,
    )
    return "blocked"


def _handle_retryable(
    conn: Any,
    video: dict,
    *,
    status: str,
    attempt_count: int,
    now_value: datetime,
    jitter: Callable[[float, float], float],
    base: float,
    cap: float,
    max_attempts: int,
    err: str | None,
) -> str:
    now_iso = now_value.isoformat()
    if attempt_count >= max_attempts:
        _persist(
            conn, video, transcript_status="permanent_error", attempt_count=attempt_count,
            next_retry_at=None,
            last_error=f"max_attempts ({max_attempts}) reached; last={status}: {err}",
            fetched_at=now_iso,
        )
        return "permanent_error"
    backoff = compute_backoff(attempt_count, base=base, cap=cap, jitter=jitter)
    next_retry_at = (now_value + timedelta(seconds=backoff)).isoformat()
    _persist(
        conn, video, transcript_status=status, attempt_count=attempt_count,
        next_retry_at=next_retry_at, last_error=err, fetched_at=now_iso,
    )
    return status


def process_video(
    conn: Any,
    video: dict,
    *,
    api: Any,
    now: Callable[[], datetime],
    sleep: Callable[[float], None],
    jitter: Callable[[float, float], float],
    config: dict | None = None,
) -> str:
    """Run one fetch attempt for ``video`` and persist the resulting state.

    Returns the resulting ``transcript_status``. Assumes the caller has already
    gated on ``next_retry_at`` (the sweep does); always attempts a fetch.
    """
    cfg = config or DEFAULT_CONFIG
    max_attempts = int(cfg["transcript_max_attempts"])
    base = float(cfg["transcript_backoff_base_seconds"])
    cap = float(cfg["transcript_backoff_cap_seconds"])

    now_value = now()
    now_iso = now_value.isoformat()
    attempt_count = (video.get("attempt_count") or 0) + 1

    status, text, transcript_type, err = _try_fetch(api, video["video_id"], video.get("lang"))

    if status == "ok":
        _persist(
            conn, video, transcript_status="ok", attempt_count=attempt_count,
            next_retry_at=None, last_error=None, fetched_at=now_iso,
            transcript=text, transcript_type=transcript_type,
        )
        return "ok"

    if status in _TERMINAL_NO_RETRY:
        _persist(
            conn, video, transcript_status=status, attempt_count=attempt_count,
            next_retry_at=None, last_error=err, fetched_at=now_iso,
        )
        return status

    if status == "blocked":
        return _handle_blocked(
            conn, video, api=api, attempt_count=attempt_count, now_iso=now_iso,
            sleep=sleep, jitter=jitter, base=base, cap=cap, max_attempts=max_attempts,
            first_error=err,
        )

    return _handle_retryable(
        conn, video, status=status, attempt_count=attempt_count, now_value=now_value,
        jitter=jitter, base=base, cap=cap, max_attempts=max_attempts, err=err,
    )


def _collect_retryable(conn: Any) -> list[dict]:
    videos: list[dict] = []
    for status in _RETRYABLE_STATUSES:
        offset = 0
        while True:
            batch = news_store.list_videos(
                conn, transcript_status=status, limit=_PAGE, offset=offset
            )
            videos.extend(batch)
            if len(batch) < _PAGE:
                break
            offset += _PAGE
    return videos


def fetch_pending_transcripts(
    conn: Any,
    *,
    api: Any = None,
    now: Callable[[], datetime] | None = None,
    sleep: Callable[[float], None] | None = None,
    jitter: Callable[[float, float], float] | None = None,
    config: dict | None = None,
) -> dict:
    """Sweep every non-``ok``, non-terminal video that is due and fetch it.

    Returns an operator-visible partial-success summary of counts per resulting
    status (plus ``total`` / ``attempted`` / ``skipped_not_due``); the summary is
    logged at INFO (counts only — never transcript text).
    """
    cfg = config or DEFAULT_CONFIG
    now = now or _utcnow
    sleep = time.sleep if sleep is None else sleep
    jitter = jitter or random.uniform
    if api is None:
        api = _default_api(int(cfg["transcript_fetch_timeout_seconds"]))

    summary = {
        "total": 0, "attempted": 0, "skipped_not_due": 0,
        "ok": 0, "no_captions": 0, "blocked": 0,
        "rate_limited": 0, "transient_error": 0, "permanent_error": 0,
    }
    for video in _collect_retryable(conn):
        summary["total"] += 1
        if not _is_due(video, now()):
            summary["skipped_not_due"] += 1
            continue
        result = process_video(
            conn, video, api=api, now=now, sleep=sleep, jitter=jitter, config=cfg
        )
        summary["attempted"] += 1
        summary[result] = summary.get(result, 0) + 1

    logger.info("transcript sweep summary: %s", summary)
    return summary
