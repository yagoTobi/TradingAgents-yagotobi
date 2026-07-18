"""Tests for the ToS-safe Dataroma derived-only ingestion pipeline.

The whole point of this module is a hard TRANSFORM BOUNDARY: raw scraped rows,
weights, share counts, and HTML markup are parsed internally but NEVER cross
into the returned DTOs, the persisted ``dataroma_snapshots`` rows, an API-shaped
payload, or the logs. These tests feed known raw HTML fixtures through the
pipeline and assert that the known raw substrings appear nowhere downstream.

Also covers: derived-summary persistence with ``source_url`` citation + correct
``kind``s, the injected-clock TTL cache (a second fetch within the window does
not re-scrape), the RSS feed being used only as a trigger (never persisted), and
graceful degradation on fetch failure.

Mirrors ``tests/test_news_store.py`` style: ``@pytest.mark.unit``, ``tmp_path``
db, explicit path passed to ``open_db``. All network is mocked — no live calls.
"""
from __future__ import annotations

import dataclasses
import datetime
import json
import logging
from pathlib import Path

import pytest

from tradingagents.dataflows import dataroma
from tradingagents.storage import news_store

# ---- known raw values planted in the fixtures — must NOT leak downstream ----
RAW_TICKER = "ZZZRAWTICKER"
RAW_WEIGHT = "37.42%"
RAW_SHARES = "1234567"
RAW_HTML_MARKER = '<td class="raw">'
RAW_RSS_MARKER = "ZZZRAWRSSITEM"

# home.php aggregate fixture. Known data-row counts:
#   most_bought=3, most_sold=1, big_bets=2, top_owned=4  (header <th> rows excluded)
AGG_HTML = f"""<html><body>
<h2>Most Recent Buys</h2>
<table id="most_bought">
  <tr><th>Stock</th><th>Activity</th></tr>
  <tr>{RAW_HTML_MARKER}{RAW_TICKER}</td><td class="raw">{RAW_WEIGHT}</td></tr>
  <tr><td>AAA</td><td>10.10%</td></tr>
  <tr><td>BBB</td><td>5.00%</td></tr>
</table>
<h2>Most Recent Sells</h2>
<table id="most_sold">
  <tr><th>Stock</th><th>Activity</th></tr>
  <tr><td>CCC</td><td>3.00%</td></tr>
</table>
<h2>Big Bets</h2>
<table id="big_bets">
  <tr><th>Stock</th></tr>
  <tr><td>DDD</td></tr>
  <tr><td>EEE</td></tr>
</table>
<h2>Top Owned</h2>
<table id="top_owned">
  <tr><th>Stock</th></tr>
  <tr><td>FFF</td></tr>
  <tr><td>GGG</td></tr>
  <tr><td>HHH</td></tr>
  <tr><td>III</td></tr>
</table>
</body></html>"""

# holdings.php?m=BRK investor fixture. Known data-row count: 2.
INVESTOR_HTML = f"""<html><body>
<h1>Berkshire Hathaway - BRK</h1>
<table id="holdings">
  <tr><th>Stock</th><th>% of Portfolio</th><th>Shares</th></tr>
  <tr>{RAW_HTML_MARKER}{RAW_TICKER}</td><td class="raw">{RAW_WEIGHT}</td><td>{RAW_SHARES}</td></tr>
  <tr><td>AAA</td><td>10.10%</td><td>500</td></tr>
</table>
</body></html>"""

RSS_XML = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <title>Dataroma Updates</title>
  <item><title>{RAW_RSS_MARKER} latest activity</title>
        <link>https://www.dataroma.com/m/home.php</link><guid>zzz-1</guid></item>
</channel></rss>"""

EMPTY_RSS_XML = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<rss version="2.0"><channel><title>Dataroma Updates</title></channel></rss>'
)


def fake_fetch(url: str) -> str:
    """Route the injected fetch by URL — no network."""
    return INVESTOR_HTML if "holdings.php" in url else AGG_HTML


def fake_rss_fetch(url: str) -> str:
    return RSS_XML


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "news.db"


@pytest.fixture()
def fixed_clock():
    """A deterministic, timezone-aware clock (mid-quarter so +hours stays same Q)."""
    t0 = datetime.datetime(2026, 2, 15, 12, 0, tzinfo=datetime.timezone.utc)
    return lambda: t0


# ---------- DTO contract ----------


@pytest.mark.unit
def test_dataroma_derived_has_exactly_the_allowlisted_fields():
    fields = {f.name for f in dataclasses.fields(dataroma.DataromaDerived)}
    assert fields == {
        "kind", "investor_code", "derived_summary", "count", "source_url", "as_of",
    }


# ---------- fixture HTML -> derived rows persisted with citation + kinds ----------


@pytest.mark.unit
def test_scrape_transform_persists_derived_rows_with_kinds_and_citation(db_path, fixed_clock):
    with news_store.open_db(db_path) as conn:
        produced = dataroma.refresh_dataroma(
            conn, investors=("BRK",), now=fixed_clock, fetch=fake_fetch,
        )
        rows = news_store.list_dataroma_snapshots(conn)

    present = {(r["kind"], r["investor_code"]) for r in rows}
    assert ("most_bought", news_store.AGG_INVESTOR_CODE) in present
    assert ("most_sold", news_store.AGG_INVESTOR_CODE) in present
    assert ("big_bets", news_store.AGG_INVESTOR_CODE) in present
    assert ("top_owned", news_store.AGG_INVESTOR_CODE) in present
    assert ("investor", "BRK") in present
    # refresh returns the same DTOs it persisted
    assert {(d.kind, d.investor_code) for d in produced} == present

    by_kind = {r["kind"]: r for r in rows}
    # aggregate citation is home.php; investor citation is the holdings page
    assert by_kind["most_bought"]["source_url"] == "https://www.dataroma.com/m/home.php"
    inv = next(r for r in rows if r["kind"] == "investor")
    assert "holdings.php?m=BRK" in inv["source_url"]

    # derived summary is qualitative (+ count) — no raw weights/percentages
    summary = by_kind["most_bought"]["derived_summary"]
    assert dataroma.QUARTERLY_LAG_NOTE in summary
    assert "%" not in summary
    assert RAW_TICKER not in summary


@pytest.mark.unit
def test_quarterly_lag_note_is_45_to_135_days():
    note = dataroma.QUARTERLY_LAG_NOTE
    assert "45" in note and "135" in note


@pytest.mark.unit
def test_scrape_aggregates_counts_match_fixture_rows():
    produced = dataroma.scrape_aggregates(as_of="2026Q1", fetch=fake_fetch)
    by_kind = {d.kind: d for d in produced}
    assert by_kind["most_bought"].count == 3
    assert by_kind["most_sold"].count == 1
    assert by_kind["big_bets"].count == 2
    assert by_kind["top_owned"].count == 4
    for d in produced:
        assert d.investor_code == news_store.AGG_INVESTOR_CODE
        assert dataroma.QUARTERLY_LAG_NOTE in d.derived_summary


@pytest.mark.unit
def test_scrape_investor_produces_single_derived_snapshot():
    produced = dataroma.scrape_investor("BRK", as_of="2026Q1", fetch=fake_fetch)
    assert len(produced) == 1
    d = produced[0]
    assert d.kind == "investor"
    assert d.investor_code == "BRK"
    assert d.count == 2
    assert "holdings.php?m=BRK" in d.source_url


# ---------- THE KEY TEST: no raw value crosses the transform boundary ----------


@pytest.mark.unit
def test_no_raw_values_leak_across_transform_boundary(db_path, fixed_clock, caplog):
    caplog.set_level(logging.DEBUG)
    with news_store.open_db(db_path) as conn:
        produced = dataroma.refresh_dataroma(
            conn, investors=("BRK",), now=fixed_clock,
            fetch=fake_fetch, rss_fetch=fake_rss_fetch,
        )
        # (a) persisted rows — dump the ENTIRE db as SQL text
        db_dump = "\n".join(conn.iterdump())

    # (b) returned DTOs and any API-shaped payload
    dto_text = repr(produced)
    payload_text = json.dumps(dataroma.to_api_payload(produced))
    # (c) captured log output
    log_text = caplog.text

    raw_values = (RAW_TICKER, RAW_WEIGHT, RAW_SHARES, RAW_HTML_MARKER, RAW_RSS_MARKER)
    for raw in raw_values:
        assert raw not in db_dump, f"raw {raw!r} leaked into persisted rows"
        assert raw not in dto_text, f"raw {raw!r} leaked into returned DTOs"
        assert raw not in payload_text, f"raw {raw!r} leaked into API payload"
        assert raw not in log_text, f"raw {raw!r} leaked into logs"

    # sanity: the pipeline DID run and DID log identifiers (kind), proving the
    # assertions above are not vacuously true against an empty run.
    assert produced
    assert "most_bought" in log_text


@pytest.mark.unit
def test_api_payload_only_exposes_allowlisted_fields(db_path, fixed_clock):
    produced = dataroma.scrape_aggregates(as_of="2026Q1", fetch=fake_fetch)
    payload = dataroma.to_api_payload(produced)
    allowed = {"kind", "investor_code", "derived_summary", "count", "source_url", "as_of"}
    for item in payload:
        assert set(item) == allowed


# ---------- TTL cache with injected clock ----------


@pytest.mark.unit
def test_ttl_skips_rescrape_within_window_and_refetches_after(db_path):
    calls = {"n": 0}

    def counting_fetch(url: str) -> str:
        calls["n"] += 1
        return AGG_HTML

    t0 = datetime.datetime(2026, 2, 15, 12, 0, tzinfo=datetime.timezone.utc)
    with news_store.open_db(db_path) as conn:
        # first refresh scrapes (aggregates use exactly ONE fetch of home.php)
        dataroma.refresh_dataroma(conn, investors=(), now=lambda: t0, fetch=counting_fetch)
        assert calls["n"] == 1

        # second refresh within the TTL window -> skipped, NO re-scrape
        t1 = t0 + datetime.timedelta(hours=1)
        dataroma.refresh_dataroma(conn, investors=(), now=lambda: t1, fetch=counting_fetch)
        assert calls["n"] == 1

        # after the TTL window elapses -> re-scrape
        t2 = t0 + datetime.timedelta(seconds=dataroma.DATAROMA_TTL_SECONDS + 60)
        dataroma.refresh_dataroma(conn, investors=(), now=lambda: t2, fetch=counting_fetch)
        assert calls["n"] == 2


@pytest.mark.unit
def test_ttl_is_per_investor(db_path):
    calls: dict[str, int] = {}

    def counting_fetch(url: str) -> str:
        calls[url] = calls.get(url, 0) + 1
        return fake_fetch(url)

    t0 = datetime.datetime(2026, 2, 15, 12, 0, tzinfo=datetime.timezone.utc)
    with news_store.open_db(db_path) as conn:
        dataroma.refresh_dataroma(conn, investors=("BRK", "SAM"), now=lambda: t0, fetch=counting_fetch)
        first = dict(calls)
        # within TTL — nothing re-fetched
        t1 = t0 + datetime.timedelta(hours=2)
        dataroma.refresh_dataroma(conn, investors=("BRK", "SAM"), now=lambda: t1, fetch=counting_fetch)
        assert calls == first  # no additional fetches


# ---------- RSS is only a trigger ----------


@pytest.mark.unit
def test_rss_empty_feed_suppresses_scrape_nonempty_triggers(db_path, fixed_clock):
    calls = {"n": 0}

    def counting_fetch(url: str) -> str:
        calls["n"] += 1
        return AGG_HTML

    with news_store.open_db(db_path) as conn:
        # empty feed -> no "something changed" signal -> no scrape
        produced = dataroma.refresh_dataroma(
            conn, investors=(), now=fixed_clock, fetch=counting_fetch,
            rss_fetch=lambda url: EMPTY_RSS_XML,
        )
        assert calls["n"] == 0
        assert produced == []

        # non-empty feed -> trigger -> scrape
        produced = dataroma.refresh_dataroma(
            conn, investors=(), now=fixed_clock, fetch=counting_fetch,
            rss_fetch=lambda url: RSS_XML,
        )
        assert calls["n"] == 1
        assert len(produced) == 4


# ---------- graceful degradation ----------


@pytest.mark.unit
def test_fetch_failure_degrades_to_empty_no_rows_no_raise(db_path, fixed_clock, caplog):
    caplog.set_level(logging.DEBUG)

    def failing_fetch(url: str):
        raise OSError("network down")

    with news_store.open_db(db_path) as conn:
        produced = dataroma.refresh_dataroma(
            conn, investors=("BRK",), now=fixed_clock, fetch=failing_fetch,
        )
        assert produced == []
        assert news_store.list_dataroma_snapshots(conn) == []
    # even the failure log must not carry the exception's raw message payload
    assert "network down" not in caplog.text
