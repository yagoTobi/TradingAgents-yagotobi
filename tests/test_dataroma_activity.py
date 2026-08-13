from __future__ import annotations

from datetime import datetime, timezone

import pytest

from tradingagents.dataflows import dataroma
from tradingagents.storage import news_store

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <item>
      <title>Berkshire Hathaway (BRK)</title>
      <link>https://www.dataroma.com/m/holdings.php?m=BRK</link>
      <guid>https://www.dataroma.com/m/holdings.php?m=BRK#20262</guid>
      <pubDate>Wed, 12 Aug 2026 14:00:00 GMT</pubDate>
      <description><![CDATA[
        <b>Bought:</b> AAPL, DPZ<br/>
        <b>Added to:</b> OXY<br/>
        <b>Reduced:</b> BAC<br/>
        <b>Sold out of:</b> PARA
      ]]></description>
    </item>
  </channel>
</rss>
"""


@pytest.mark.unit
def test_parse_activity_feed_normalizes_manager_quarter_and_actions():
    rows = dataroma.parse_activity_feed(RSS)

    assert len(rows) == 1
    row = rows[0]
    assert row.manager_code == "BRK"
    assert row.manager_name == "Berkshire Hathaway"
    assert row.filing_quarter == "2026Q2"
    assert row.published_at == "2026-08-12T14:00:00+00:00"
    assert row.actions == {
        "bought": ["AAPL", "DPZ"],
        "added": ["OXY"],
        "reduced": ["BAC"],
        "sold": ["PARA"],
    }


@pytest.mark.unit
def test_refresh_activity_persists_by_guid_and_updates_manager_name(tmp_path):
    def clock():
        return datetime(2026, 8, 13, tzinfo=timezone.utc)
    with news_store.open_db(tmp_path / "news.db") as conn:
        first = dataroma.refresh_dataroma_activity(
            conn,
            fetch=lambda _url: RSS,
            now=clock,
        )
        dataroma.refresh_dataroma_activity(conn, fetch=lambda _url: RSS, now=clock)
        rows = news_store.list_dataroma_activity(conn)
        managers = news_store.list_dataroma_managers(conn)

    assert first == {"seen": 1, "stored": 1}
    assert len(rows) == 1
    assert rows[0]["actions"]["bought"] == ["AAPL", "DPZ"]
    brk = next(row for row in managers if row["manager_code"] == "BRK")
    assert brk["display_name"] == "Berkshire Hathaway"
    assert brk["priority"] == 100
