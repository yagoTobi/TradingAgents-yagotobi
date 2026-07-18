"""Tests for the transcript fetch state machine (cockpit M3, Task 3).

Covers the pinned ``youtube-transcript-api==1.2.4`` fetch path: per-language
fetch, ``transcript_type`` (manual/auto) from ``is_generated``, failure
classification into the ``news_store.TRANSCRIPT_STATUSES`` set, and the bounded
retry / backoff / terminal-status policy.

EVERY youtube-transcript-api call is MOCKED — a ``MagicMock`` api whose
``fetch`` is configured with ``return_value`` / ``side_effect``. The clock,
sleep, and jitter are INJECTED: no real wall-clock, no real sleeping, and a
deterministic ``jitter`` (return the full computed backoff) so ``next_retry_at``
is exactly assertable.

v1.2.4 exception reality (verified against the installed package, not training
data): there is NO ``TooManyRequests`` class — a raw HTTP 429 is raised as
``IpBlocked`` (a subclass of ``RequestBlocked``), and other HTTP failures are
wrapped in ``YouTubeRequestFailed`` (which stores only ``.reason``, the
stringified ``requests.HTTPError``). The classifier therefore derives
``rate_limited`` from a ``YouTubeRequestFailed`` whose reason carries a 429 /
"Too Many Requests" marker (the transport-level rate-limit signal), and maps
``IpBlocked``/``RequestBlocked`` bot-detection blocks to ``blocked``.

Mirrors the style of ``tests/test_youtube_ingest.py`` / ``tests/test_news_store.py``:
``@pytest.mark.unit``, ``tmp_path`` db, explicit path passed to ``open_db``.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from requests import HTTPError
from youtube_transcript_api import (
    FetchedTranscript,
    FetchedTranscriptSnippet,
    IpBlocked,
    NoTranscriptFound,
    TranscriptsDisabled,
    YouTubeRequestFailed,
)

from tradingagents.dataflows import transcripts
from tradingagents.storage import news_store

# A fixed, timezone-aware "now" so backoff math is exactly predictable.
NOW = dt.datetime(2026, 7, 18, 12, 0, 0, tzinfo=dt.timezone.utc)

# Deterministic full-jitter: return the whole computed backoff (upper bound), so
# next_retry_at == now + raw_backoff with no randomness.
MAX_JITTER = lambda lo, hi: hi  # noqa: E731


class _Clock:
    """A settable fake clock; call it to read, assign ``.t`` to advance."""

    def __init__(self, t: dt.datetime):
        self.t = t

    def __call__(self) -> dt.datetime:
        return self.t


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "news.db"


def _seed(conn, video_id, *, lang="en", status="pending", attempt_count=0,
          next_retry_at=None, channel_id="UCx", channel_name="Chan", title="A title"):
    """Insert a video row in a given transcript state."""
    news_store.upsert_video(
        conn,
        video_id=video_id,
        channel_id=channel_id,
        channel_name=channel_name,
        lang=lang,
        title=title,
        published_at="2026-07-15T10:00:00+00:00",
        url=f"https://www.youtube.com/watch?v={video_id}",
        transcript_status=status,
        attempt_count=attempt_count,
        next_retry_at=next_retry_at,
    )


def _fetched(*, is_generated: bool, texts=("hello", "world"),
             video_id="vid", language="English", language_code="en") -> FetchedTranscript:
    """A real v1.2.4 FetchedTranscript (the shape ``api.fetch`` returns)."""
    return FetchedTranscript(
        snippets=[FetchedTranscriptSnippet(text=t, start=float(i), duration=1.0)
                  for i, t in enumerate(texts)],
        video_id=video_id,
        language=language,
        language_code=language_code,
        is_generated=is_generated,
    )


def _rate_limit_error(video_id="vid") -> YouTubeRequestFailed:
    """A YouTubeRequestFailed carrying a 429 — the v1.2.4 rate-limit surface."""
    return YouTubeRequestFailed(
        video_id, HTTPError("429 Client Error: Too Many Requests for url: https://x")
    )


def _transient_error(video_id="vid") -> YouTubeRequestFailed:
    """A YouTubeRequestFailed carrying a non-429 (transient) HTTP failure."""
    return YouTubeRequestFailed(
        video_id, HTTPError("503 Server Error: Service Unavailable for url: https://x")
    )


def _process(conn, video_id, api, clock, sleep=None, jitter=MAX_JITTER, config=None):
    """Load the row and run the single-video state machine with injected deps."""
    video = news_store.get_video(conn, video_id)
    return transcripts.process_video(
        conn,
        video,
        api=api,
        now=clock,
        sleep=sleep or MagicMock(),
        jitter=jitter,
        config=config,
    )


# ---------- classify_exception: maps real v1.2.4 exceptions to statuses ----------


@pytest.mark.unit
def test_classify_no_captions():
    assert transcripts.classify_exception(TranscriptsDisabled("v")) == "no_captions"
    assert transcripts.classify_exception(NoTranscriptFound("v", ["en"], None)) == "no_captions"


@pytest.mark.unit
def test_classify_blocked_from_ipblocked():
    # IpBlocked (429 / datacenter bot-detection) -> blocked.
    assert transcripts.classify_exception(IpBlocked("v")) == "blocked"


@pytest.mark.unit
def test_classify_rate_limited_from_429_request_failed():
    assert transcripts.classify_exception(_rate_limit_error()) == "rate_limited"


@pytest.mark.unit
def test_classify_transient_from_non_429_request_failed():
    assert transcripts.classify_exception(_transient_error()) == "transient_error"


@pytest.mark.unit
def test_classify_unexpected_error_is_transient():
    # A bare network/other error is retryable-transient, never a crash.
    assert transcripts.classify_exception(RuntimeError("boom")) == "transient_error"


# ---------- ok: successful fetch stores transcript + type ----------


@pytest.mark.unit
def test_fetch_ok_stores_transcript_and_manual_type(db_path: Path):
    api = MagicMock()
    api.fetch.return_value = _fetched(is_generated=False, texts=("hola", "mundo"))
    with news_store.open_db(db_path) as conn:
        _seed(conn, "vid_ok", lang="en")
        status = _process(conn, "vid_ok", api, _Clock(NOW))
        assert status == "ok"

        row = news_store.get_video(conn, "vid_ok")
        assert row["transcript_status"] == "ok"
        assert row["transcript"] == "hola mundo"
        assert row["transcript_type"] == "manual"      # is_generated=False
        assert row["attempt_count"] == 1
        assert row["next_retry_at"] is None
        assert row["last_error"] is None
        assert row["fetched_at"] is not None


@pytest.mark.unit
def test_fetch_ok_auto_generated_sets_auto_type(db_path: Path):
    api = MagicMock()
    api.fetch.return_value = _fetched(is_generated=True)
    with news_store.open_db(db_path) as conn:
        _seed(conn, "vid_auto")
        assert _process(conn, "vid_auto", api, _Clock(NOW)) == "ok"
        assert news_store.get_video(conn, "vid_auto")["transcript_type"] == "auto"


@pytest.mark.unit
def test_fetch_ok_preserves_non_transcript_fields(db_path: Path):
    # upsert_video is a full-row replace; the state machine must round-trip
    # title / channel / url rather than clobber them to NULL.
    api = MagicMock()
    api.fetch.return_value = _fetched(is_generated=False)
    with news_store.open_db(db_path) as conn:
        _seed(conn, "vid_keep", channel_id="UCkeep", channel_name="Keeper",
              title="Do not lose me")
        _process(conn, "vid_keep", api, _Clock(NOW))
        row = news_store.get_video(conn, "vid_keep")
        assert row["title"] == "Do not lose me"
        assert row["channel_id"] == "UCkeep"
        assert row["channel_name"] == "Keeper"
        assert row["url"] == "https://www.youtube.com/watch?v=vid_keep"


# ---------- no_captions: terminal immediately, never retried ----------


@pytest.mark.unit
@pytest.mark.parametrize("exc", [
    TranscriptsDisabled("vid_nc"),
    NoTranscriptFound("vid_nc", ["en"], None),
])
def test_no_captions_is_terminal_immediately(db_path: Path, exc):
    api = MagicMock()
    api.fetch.side_effect = exc
    with news_store.open_db(db_path) as conn:
        _seed(conn, "vid_nc")
        status = _process(conn, "vid_nc", api, _Clock(NOW))
        assert status == "no_captions"

        row = news_store.get_video(conn, "vid_nc")
        assert row["transcript_status"] == "no_captions"
        assert row["next_retry_at"] is None      # terminal
        assert row["attempt_count"] == 1
        assert api.fetch.call_count == 1          # NOT retried


# ---------- blocked: retry ONCE, then terminal ----------


@pytest.mark.unit
def test_blocked_retries_once_then_terminal(db_path: Path):
    api = MagicMock()
    # IpBlocked on both the first attempt and the single in-call retry.
    api.fetch.side_effect = [IpBlocked("vid_b"), IpBlocked("vid_b")]
    sleep = MagicMock()
    with news_store.open_db(db_path) as conn:
        _seed(conn, "vid_b")
        status = _process(conn, "vid_b", api, _Clock(NOW), sleep=sleep)
        assert status == "blocked"

        row = news_store.get_video(conn, "vid_b")
        assert row["transcript_status"] == "blocked"
        assert row["next_retry_at"] is None        # terminal after the retry
        assert row["attempt_count"] == 2           # both attempts counted
        assert api.fetch.call_count == 2           # retried exactly once
        assert sleep.call_count == 1               # bounded backoff between the two


@pytest.mark.unit
def test_blocked_then_ok_on_retry(db_path: Path):
    api = MagicMock()
    api.fetch.side_effect = [IpBlocked("vid_br"), _fetched(is_generated=True)]
    with news_store.open_db(db_path) as conn:
        _seed(conn, "vid_br")
        status = _process(conn, "vid_br", api, _Clock(NOW))
        assert status == "ok"
        row = news_store.get_video(conn, "vid_br")
        assert row["transcript_status"] == "ok"
        assert row["attempt_count"] == 2
        assert row["next_retry_at"] is None


# ---------- rate_limited: retryable, next_retry_at = now + backoff ----------


@pytest.mark.unit
def test_rate_limited_sets_next_retry_at_and_is_retryable(db_path: Path):
    api = MagicMock()
    api.fetch.side_effect = _rate_limit_error("vid_rl")
    with news_store.open_db(db_path) as conn:
        _seed(conn, "vid_rl")
        status = _process(conn, "vid_rl", api, _Clock(NOW))
        assert status == "rate_limited"

        row = news_store.get_video(conn, "vid_rl")
        assert row["transcript_status"] == "rate_limited"
        assert row["attempt_count"] == 1
        # base=2, attempt=1 -> min(3600, 2*2**0)=2; full jitter (max) -> 2s.
        expected = NOW + dt.timedelta(seconds=2)
        assert dt.datetime.fromisoformat(row["next_retry_at"]) == expected
        assert row["last_error"] is not None       # classified, not crashed
        assert api.fetch.call_count == 1           # deferred, not in-call retried


@pytest.mark.unit
def test_rate_limited_backoff_grows_with_attempt(db_path: Path):
    # A row already on its 3rd attempt: base=2, attempt=3 -> 2*2**2 = 8s.
    api = MagicMock()
    api.fetch.side_effect = _rate_limit_error("vid_rl3")
    with news_store.open_db(db_path) as conn:
        _seed(conn, "vid_rl3", status="rate_limited", attempt_count=2,
              next_retry_at=(NOW - dt.timedelta(seconds=1)).isoformat())
        _process(conn, "vid_rl3", api, _Clock(NOW))
        row = news_store.get_video(conn, "vid_rl3")
        assert row["attempt_count"] == 3
        assert dt.datetime.fromisoformat(row["next_retry_at"]) == NOW + dt.timedelta(seconds=8)


@pytest.mark.unit
def test_backoff_is_capped(db_path: Path):
    # Large attempt count: raw backoff would blow past the cap; must clamp to cap.
    api = MagicMock()
    api.fetch.side_effect = _rate_limit_error("vid_cap")
    cfg = {
        "transcript_max_attempts": 100,          # keep it retryable, not forced-terminal
        "transcript_backoff_base_seconds": 2,
        "transcript_backoff_cap_seconds": 3600,
        "transcript_fetch_timeout_seconds": 30,
    }
    with news_store.open_db(db_path) as conn:
        _seed(conn, "vid_cap", status="rate_limited", attempt_count=40,
              next_retry_at=(NOW - dt.timedelta(seconds=1)).isoformat())
        _process(conn, "vid_cap", api, _Clock(NOW), config=cfg)
        row = news_store.get_video(conn, "vid_cap")
        assert dt.datetime.fromisoformat(row["next_retry_at"]) == NOW + dt.timedelta(seconds=3600)


# ---------- max_attempts: a retryable status hitting the cap -> permanent_error ----------


@pytest.mark.unit
def test_max_attempts_forces_terminal_permanent_error(db_path: Path):
    api = MagicMock()
    api.fetch.side_effect = _transient_error("vid_max")   # retryable classification
    with news_store.open_db(db_path) as conn:
        # attempt_count=4, default max=5: this attempt (=>5) exhausts the budget.
        _seed(conn, "vid_max", status="transient_error", attempt_count=4,
              next_retry_at=(NOW - dt.timedelta(seconds=1)).isoformat())
        status = _process(conn, "vid_max", api, _Clock(NOW))
        assert status == "permanent_error"

        row = news_store.get_video(conn, "vid_max")
        assert row["transcript_status"] == "permanent_error"
        assert row["attempt_count"] == 5
        assert row["next_retry_at"] is None        # terminal, no further retries


# ---------- backoff gating: not fetched before due, fetched when due ----------


@pytest.mark.unit
def test_not_due_video_is_not_fetched(db_path: Path):
    api = MagicMock()
    clock = _Clock(NOW)
    future = (NOW + dt.timedelta(seconds=100)).isoformat()
    with news_store.open_db(db_path) as conn:
        _seed(conn, "vid_gate", status="rate_limited", attempt_count=1, next_retry_at=future)
        summary = transcripts.fetch_pending_transcripts(
            conn, api=api, now=clock, sleep=MagicMock(), jitter=MAX_JITTER,
        )
        assert api.fetch.call_count == 0           # gated: now < next_retry_at
        assert summary["skipped_not_due"] == 1
        assert summary["attempted"] == 0
        # status unchanged
        assert news_store.get_video(conn, "vid_gate")["transcript_status"] == "rate_limited"


@pytest.mark.unit
def test_due_video_is_fetched(db_path: Path):
    api = MagicMock()
    api.fetch.return_value = _fetched(is_generated=False)
    clock = _Clock(NOW)
    past = (NOW - dt.timedelta(seconds=1)).isoformat()
    with news_store.open_db(db_path) as conn:
        _seed(conn, "vid_due", status="rate_limited", attempt_count=1, next_retry_at=past)
        summary = transcripts.fetch_pending_transcripts(
            conn, api=api, now=clock, sleep=MagicMock(), jitter=MAX_JITTER,
        )
        assert api.fetch.call_count == 1           # due: now >= next_retry_at
        assert summary["attempted"] == 1
        assert summary["ok"] == 1
        assert news_store.get_video(conn, "vid_due")["transcript_status"] == "ok"


@pytest.mark.unit
def test_sweep_skips_ok_and_terminal_videos(db_path: Path):
    # Only pending / rate_limited / transient_error are re-swept; ok + terminal
    # (no_captions / blocked / permanent_error) are never re-fetched.
    api = MagicMock()
    api.fetch.return_value = _fetched(is_generated=False)
    with news_store.open_db(db_path) as conn:
        _seed(conn, "v_ok", status="ok")
        _seed(conn, "v_nc", status="no_captions")
        _seed(conn, "v_bl", status="blocked")
        _seed(conn, "v_pe", status="permanent_error")
        _seed(conn, "v_pending", status="pending")
        summary = transcripts.fetch_pending_transcripts(
            conn, api=api, now=_Clock(NOW), sleep=MagicMock(), jitter=MAX_JITTER,
        )
        assert api.fetch.call_count == 1           # only the pending one
        assert summary["total"] == 1
        assert summary["ok"] == 1


# ---------- Spanish: Cava (lang es) MUST request ['es'] ----------


@pytest.mark.unit
def test_spanish_channel_requests_es_language(db_path: Path):
    api = MagicMock()
    api.fetch.return_value = _fetched(is_generated=False, language="Spanish", language_code="es")
    with news_store.open_db(db_path) as conn:
        _seed(conn, "vid_es", lang="es", channel_name="José Luis Cava")
        _process(conn, "vid_es", api, _Clock(NOW))
        api.fetch.assert_called_once_with("vid_es", languages=["es"])


@pytest.mark.unit
def test_english_channel_requests_en_language(db_path: Path):
    api = MagicMock()
    api.fetch.return_value = _fetched(is_generated=False)
    with news_store.open_db(db_path) as conn:
        _seed(conn, "vid_en", lang="en")
        _process(conn, "vid_en", api, _Clock(NOW))
        api.fetch.assert_called_once_with("vid_en", languages=["en"])


# ---------- compute_backoff: the full-jitter formula in isolation ----------


@pytest.mark.unit
def test_compute_backoff_full_jitter_bounds():
    # Full jitter draws uniformly in [0, min(cap, base*2**(n-1))].
    raw_seen = []
    def spy_jitter(lo, hi):
        raw_seen.append((lo, hi))
        return hi
    val = transcripts.compute_backoff(4, base=2, cap=3600, jitter=spy_jitter)
    assert raw_seen == [(0.0, 16.0)]     # 2 * 2**3 = 16
    assert val == 16.0


@pytest.mark.unit
def test_compute_backoff_respects_cap():
    assert transcripts.compute_backoff(50, base=2, cap=3600, jitter=lambda lo, hi: hi) == 3600.0
