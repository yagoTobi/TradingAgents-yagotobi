"""Tests for the YouTube RSS/Atom ingestion path (cockpit M3, Task 2).

Covers the committed-channel config (`load_channels` returns exactly the four
UC ids with correct langs — NO live handle resolution), the feedparser-driven
poll that upserts *new* videos by ``video_id`` without clobbering an existing
row's transcript fields, the ``resolve_channel_id`` handle helper (used only for
FUTURE additions, tested against fixture HTML — never the network), and the
error-surfacing contract: a 404 / malformed feed RAISES (or is recorded by
``ingest_channels``) rather than silently returning 0.

All network is mocked: ``feedparser.parse`` is monkeypatched (a fixture Atom
string is parsed offline, or a synthetic 404/429 ``FeedParserDict`` is returned)
and ``youtube._fetch_html`` is monkeypatched for the resolver. No live calls.

Mirrors the style of ``tests/test_news_store.py`` / ``tests/test_reddit_fallback.py``:
``@pytest.mark.unit``, ``tmp_path`` db, explicit path passed to ``open_db``.
"""
from __future__ import annotations

from pathlib import Path

import feedparser
import pytest

from tradingagents.dataflows import youtube
from tradingagents.storage import news_store

# ---------- fixtures ----------


@pytest.fixture(autouse=True)
def _stub_feed_http(monkeypatch):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self):
            return b""

    monkeypatch.setattr(youtube, "urlopen", lambda *args, **kwargs: Response())


# A YouTube Atom feed (the real shape of
# https://www.youtube.com/feeds/videos.xml?channel_id=<id>): the `yt:` namespace
# carries <yt:videoId>, which feedparser maps to entry.yt_videoid.
FIXTURE_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015"
      xmlns:media="http://search.yahoo.com/mrss/"
      xmlns="http://www.w3.org/2005/Atom">
  <title>José Luis Cava</title>
  <entry>
    <id>yt:video:dQw4w9WgXcQ</id>
    <yt:videoId>dQw4w9WgXcQ</yt:videoId>
    <title>Análisis semanal del S&amp;P 500</title>
    <link rel="alternate" href="https://www.youtube.com/watch?v=dQw4w9WgXcQ"/>
    <published>2026-07-15T10:00:00+00:00</published>
  </entry>
  <entry>
    <id>yt:video:AbCdEfGh123</id>
    <yt:videoId>AbCdEfGh123</yt:videoId>
    <title>Segundo vídeo de la semana</title>
    <link rel="alternate" href="https://www.youtube.com/watch?v=AbCdEfGh123"/>
    <published>2026-07-14T09:30:00+00:00</published>
  </entry>
</feed>
"""

# An entry WITHOUT <yt:videoId> — exercises the fallback that parses the id from
# <id>yt:video:...</id> (and, failing that, the watch?v= link).
FIXTURE_ATOM_NO_YTID = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Fallback channel</title>
  <entry>
    <id>yt:video:FALLBACK123</id>
    <title>No yt namespace here</title>
    <link rel="alternate" href="https://www.youtube.com/watch?v=FALLBACK123"/>
    <published>2026-07-13T08:00:00+00:00</published>
  </entry>
</feed>
"""

# A trimmed YouTube channel page: the UC id shows up in the canonical link, an
# itemprop meta tag, and the embedded ytInitialData JSON. resolve_channel_id
# only needs to find ONE of them.
FIXTURE_CHANNEL_HTML = """<!DOCTYPE html><html><head>
<link rel="canonical" href="https://www.youtube.com/channel/UCvCCLJkQpRg0NdT3zNcI08A">
<meta itemprop="channelId" content="UCvCCLJkQpRg0NdT3zNcI08A">
</head><body>
<script>var ytInitialData = {"metadata":{"channelMetadataRenderer":{"channelId":"UCvCCLJkQpRg0NdT3zNcI08A"}}};</script>
</body></html>"""


def _fake_feed(*, status=None, bozo=0, entries=None, headers=None):
    """A synthetic feedparser result (no network) for status/bozo error paths."""
    d = feedparser.util.FeedParserDict()
    if status is not None:
        d["status"] = status
    d["bozo"] = bozo
    d["entries"] = entries or []
    d["headers"] = headers or {}
    return d


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "news.db"


# ---------- committed channel config ----------


@pytest.mark.unit
def test_load_channels_returns_the_four_committed_uc_ids():
    channels = youtube.load_channels()
    by_id = {c["channel_id"]: c for c in channels}

    # Exactly the four committed ids — nothing resolved live, nothing extra.
    assert set(by_id) == {
        "UCvCCLJkQpRg0NdT3zNcI08A",  # José Luis Cava
        "UCrTTBSUr0zhPU56UQljag5A",  # Sven Carlin
        "UCc9J8pSak1Aieeoh1Gr_Zxg",  # Beat The Denominator
        "UCDXTQ8nWmx_EhZ2v-kp7QxA",  # Ben Felix
    }
    assert len(channels) == 4

    # Per-channel language: Cava is Spanish, the other three are English.
    assert by_id["UCvCCLJkQpRg0NdT3zNcI08A"]["lang"] == "es"
    assert by_id["UCrTTBSUr0zhPU56UQljag5A"]["lang"] == "en"
    assert by_id["UCc9J8pSak1Aieeoh1Gr_Zxg"]["lang"] == "en"
    assert by_id["UCDXTQ8nWmx_EhZ2v-kp7QxA"]["lang"] == "en"

    # Names are carried through for display / storage.
    assert by_id["UCvCCLJkQpRg0NdT3zNcI08A"]["name"] == "José Luis Cava"


# ---------- poll_channel: happy path ----------


@pytest.mark.unit
def test_poll_channel_upserts_new_videos(db_path: Path, monkeypatch):
    parsed = feedparser.parse(FIXTURE_ATOM)
    monkeypatch.setattr(feedparser, "parse", lambda *a, **k: parsed)

    with news_store.open_db(db_path) as conn:
        added = youtube.poll_channel(
            conn,
            channel_id="UCvCCLJkQpRg0NdT3zNcI08A",
            channel_name="José Luis Cava",
            lang="es",
        )
        assert added == 2

        first = news_store.get_video(conn, "dQw4w9WgXcQ")
        assert first is not None
        assert first["title"] == "Análisis semanal del S&P 500"
        assert first["channel_id"] == "UCvCCLJkQpRg0NdT3zNcI08A"
        assert first["channel_name"] == "José Luis Cava"
        assert first["lang"] == "es"
        assert first["url"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        assert first["published_at"] == "2026-07-15T10:00:00+00:00"
        # New videos are left for Task 3 (transcript fetch) to pick up.
        assert first["transcript_status"] == "pending"

        assert news_store.get_video(conn, "AbCdEfGh123") is not None


@pytest.mark.unit
def test_poll_channel_video_id_fallback_when_no_yt_videoid(db_path: Path, monkeypatch):
    parsed = feedparser.parse(FIXTURE_ATOM_NO_YTID)
    monkeypatch.setattr(feedparser, "parse", lambda *a, **k: parsed)

    with news_store.open_db(db_path) as conn:
        added = youtube.poll_channel(
            conn, channel_id="UCfallback", channel_name="Fallback", lang="en"
        )
        assert added == 1
        assert news_store.get_video(conn, "FALLBACK123") is not None


@pytest.mark.unit
def test_poll_channel_skips_existing_and_preserves_transcript(db_path: Path, monkeypatch):
    parsed = feedparser.parse(FIXTURE_ATOM)
    monkeypatch.setattr(feedparser, "parse", lambda *a, **k: parsed)

    with news_store.open_db(db_path) as conn:
        # A video already ingested AND transcribed by a prior sweep / Task 3.
        news_store.upsert_video(
            conn,
            video_id="dQw4w9WgXcQ",
            channel_id="UCvCCLJkQpRg0NdT3zNcI08A",
            channel_name="José Luis Cava",
            lang="es",
            title="Análisis semanal del S&P 500",
            transcript="already fetched transcript body",
            transcript_status="ok",
        )

        added = youtube.poll_channel(
            conn,
            channel_id="UCvCCLJkQpRg0NdT3zNcI08A",
            channel_name="José Luis Cava",
            lang="es",
        )
        # Only the genuinely-new second video is added.
        assert added == 1

        # The pre-existing row's transcript fields are untouched (no clobber).
        existing = news_store.get_video(conn, "dQw4w9WgXcQ")
        assert existing["transcript"] == "already fetched transcript body"
        assert existing["transcript_status"] == "ok"


# ---------- resolve_channel_id (FUTURE additions only; fixture HTML, no net) ----------


@pytest.mark.unit
def test_resolve_channel_id_extracts_uc_from_fixture_html(monkeypatch):
    monkeypatch.setattr(youtube, "_fetch_html", lambda *a, **k: FIXTURE_CHANNEL_HTML)
    resolved = youtube.resolve_channel_id("@joseluiscava")
    assert resolved == "UCvCCLJkQpRg0NdT3zNcI08A"


@pytest.mark.unit
def test_resolve_channel_id_raises_when_not_found(monkeypatch):
    monkeypatch.setattr(youtube, "_fetch_html", lambda *a, **k: "<html>no channel here</html>")
    with pytest.raises(youtube.YouTubeResolveError):
        youtube.resolve_channel_id("@nobody")


# ---------- error surfacing: 404 / malformed must NOT silently skip ----------


@pytest.mark.unit
def test_poll_channel_404_surfaces_error(db_path: Path, monkeypatch):
    monkeypatch.setattr(feedparser, "parse", lambda *a, **k: _fake_feed(status=404))
    with news_store.open_db(db_path) as conn:
        with pytest.raises(youtube.YouTubeFeedError):
            youtube.poll_channel(
                conn, channel_id="UCdoesnotexist", channel_name="Gone", lang="en"
            )
        # And nothing was written on the failed poll.
        assert news_store.list_videos(conn) == []


@pytest.mark.unit
def test_poll_channel_bozo_malformed_surfaces_error(db_path: Path, monkeypatch):
    monkeypatch.setattr(
        feedparser,
        "parse",
        lambda *a, **k: _fake_feed(status=200, bozo=1, entries=[]),
    )
    with news_store.open_db(db_path) as conn, pytest.raises(youtube.YouTubeFeedError):
        youtube.poll_channel(
            conn, channel_id="UCmalformed", channel_name="Broken", lang="en"
        )


@pytest.mark.unit
def test_ingest_channels_records_per_channel_error_not_silent_zero(db_path: Path, monkeypatch):
    # Every channel 404s: ingest must RECORD the errors (surface them), not just
    # return added=0 as if the feeds were merely empty.
    monkeypatch.setattr(feedparser, "parse", lambda *a, **k: _fake_feed(status=404))
    with news_store.open_db(db_path) as conn:
        result = youtube.ingest_channels(conn)

    assert result["added"] == 0
    assert set(result["errors"]) == {
        "UCvCCLJkQpRg0NdT3zNcI08A",
        "UCrTTBSUr0zhPU56UQljag5A",
        "UCc9J8pSak1Aieeoh1Gr_Zxg",
        "UCDXTQ8nWmx_EhZ2v-kp7QxA",
    }
    assert "404" in result["errors"]["UCvCCLJkQpRg0NdT3zNcI08A"]


# ---------- 429 rate-limit: back off once, then succeed (house style) ----------


@pytest.mark.unit
def test_poll_channel_retries_once_on_429(db_path: Path, monkeypatch):
    good = feedparser.parse(FIXTURE_ATOM)
    calls = {"n": 0}

    def fake_parse(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            return _fake_feed(status=429, headers={"retry-after": "0"})
        return good

    monkeypatch.setattr(feedparser, "parse", fake_parse)
    # Don't actually sleep during the backoff.
    monkeypatch.setattr(youtube.time, "sleep", lambda *_: None)

    with news_store.open_db(db_path) as conn:
        added = youtube.poll_channel(
            conn, channel_id="UCratelimited", channel_name="Busy", lang="en"
        )

    assert calls["n"] == 2  # first 429, retried once -> success
    assert added == 2
