"""
Tests for new data vendor integrations: FinnHub, EODHD, Reddit, Twitter.

Unit tests: mocked — no real API calls, run always.
Integration tests: real calls — skipped when API key env var is absent.
"""

import os
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _skip_if_no_key(*env_vars):
    missing = [v for v in env_vars if not os.environ.get(v)]
    if missing:
        pytest.skip(f"Missing env vars: {', '.join(missing)}")


# ---------------------------------------------------------------------------
# FinnHub — unit
# ---------------------------------------------------------------------------

@pytest.mark.unit
class TestFinnHubUnit:
    def test_raises_without_api_key(self, monkeypatch):
        monkeypatch.delenv("FINNHUB_API_KEY", raising=False)
        from tradingagents.dataflows.finnhub_data import _get_client
        with pytest.raises(ValueError, match="FINNHUB_API_KEY"):
            _get_client()

    def test_get_news_returns_formatted_string(self, monkeypatch):
        monkeypatch.setenv("FINNHUB_API_KEY", "test_key")
        mock_client = MagicMock()
        mock_client.company_news.return_value = [
            {
                "headline": "AAPL hits new high",
                "source": "Reuters",
                "datetime": 1704067200,  # 2024-01-01
                "summary": "Apple stock rose sharply.",
                "url": "https://example.com/article",
            }
        ]
        with patch("tradingagents.dataflows.finnhub_data._get_client", return_value=mock_client):
            from tradingagents.dataflows.finnhub_data import get_news_finnhub
            result = get_news_finnhub("AAPL", "2024-01-01", "2024-01-07")
        assert "AAPL" in result
        assert "AAPL hits new high" in result
        assert "Reuters" in result

    def test_get_news_empty_returns_no_news_message(self, monkeypatch):
        monkeypatch.setenv("FINNHUB_API_KEY", "test_key")
        mock_client = MagicMock()
        mock_client.company_news.return_value = []
        with patch("tradingagents.dataflows.finnhub_data._get_client", return_value=mock_client):
            from tradingagents.dataflows.finnhub_data import get_news_finnhub
            result = get_news_finnhub("AAPL", "2024-01-01", "2024-01-07")
        assert "No news found" in result

    def test_get_insider_transactions_returns_table(self, monkeypatch):
        monkeypatch.setenv("FINNHUB_API_KEY", "test_key")
        mock_client = MagicMock()
        mock_client.stock_insider_transactions.return_value = {
            "data": [
                {
                    "name": "Tim Cook",
                    "share": 100000,
                    "change": -5000,
                    "transactionDate": "2024-01-15",
                    "transactionCode": "S",
                }
            ]
        }
        with patch("tradingagents.dataflows.finnhub_data._get_client", return_value=mock_client):
            from tradingagents.dataflows.finnhub_data import get_insider_transactions_finnhub
            result = get_insider_transactions_finnhub("AAPL")
        assert "Tim Cook" in result
        assert "2024-01-15" in result

    def test_get_insider_transactions_empty(self, monkeypatch):
        monkeypatch.setenv("FINNHUB_API_KEY", "test_key")
        mock_client = MagicMock()
        mock_client.stock_insider_transactions.return_value = {"data": []}
        with patch("tradingagents.dataflows.finnhub_data._get_client", return_value=mock_client):
            from tradingagents.dataflows.finnhub_data import get_insider_transactions_finnhub
            result = get_insider_transactions_finnhub("AAPL")
        assert "No insider transaction data" in result


# ---------------------------------------------------------------------------
# FinnHub — integration
# ---------------------------------------------------------------------------

@pytest.mark.integration
class TestFinnHubIntegration:
    def test_get_news_live(self):
        _skip_if_no_key("FINNHUB_API_KEY")
        from tradingagents.dataflows.finnhub_data import get_news_finnhub
        result = get_news_finnhub("AAPL", "2024-01-01", "2024-01-31")
        assert isinstance(result, str)
        assert len(result) > 20

    def test_get_global_news_live(self):
        _skip_if_no_key("FINNHUB_API_KEY")
        from tradingagents.dataflows.finnhub_data import get_global_news_finnhub
        result = get_global_news_finnhub("2024-01-31", look_back_days=7, limit=5)
        assert isinstance(result, str)
        assert len(result) > 20

    def test_get_insider_transactions_live(self):
        _skip_if_no_key("FINNHUB_API_KEY")
        from tradingagents.dataflows.finnhub_data import get_insider_transactions_finnhub
        result = get_insider_transactions_finnhub("AAPL")
        assert isinstance(result, str)
        assert len(result) > 20


# ---------------------------------------------------------------------------
# EODHD — unit
# ---------------------------------------------------------------------------

@pytest.mark.unit
class TestEODHDUnit:
    def test_raises_without_api_key(self, monkeypatch):
        monkeypatch.delenv("EODHD_API_KEY", raising=False)
        from tradingagents.dataflows.eodhd_data import _get_api_key
        with pytest.raises(ValueError, match="EODHD_API_KEY"):
            _get_api_key()

    def test_get_news_returns_formatted_string(self, monkeypatch):
        monkeypatch.setenv("EODHD_API_KEY", "test_key")
        mock_response = MagicMock()
        mock_response.json.return_value = [
            {
                "title": "AAPL earnings beat",
                "source": "Bloomberg",
                "date": "2024-01-25",
                "content": "Apple reported strong quarterly earnings.",
                "link": "https://example.com/aapl-earnings",
            }
        ]
        mock_response.raise_for_status = MagicMock()
        with patch("tradingagents.dataflows.eodhd_data.requests.get", return_value=mock_response):
            from tradingagents.dataflows.eodhd_data import get_news_eodhd
            result = get_news_eodhd("AAPL", "2024-01-01", "2024-01-31")
        assert "AAPL earnings beat" in result
        assert "Bloomberg" in result

    def test_get_news_empty_returns_no_news_message(self, monkeypatch):
        monkeypatch.setenv("EODHD_API_KEY", "test_key")
        mock_response = MagicMock()
        mock_response.json.return_value = []
        mock_response.raise_for_status = MagicMock()
        with patch("tradingagents.dataflows.eodhd_data.requests.get", return_value=mock_response):
            from tradingagents.dataflows.eodhd_data import get_news_eodhd
            result = get_news_eodhd("AAPL", "2024-01-01", "2024-01-07")
        assert "No news found" in result


# ---------------------------------------------------------------------------
# EODHD — integration
# ---------------------------------------------------------------------------

@pytest.mark.integration
class TestEODHDIntegration:
    def test_get_news_live(self):
        _skip_if_no_key("EODHD_API_KEY")
        from tradingagents.dataflows.eodhd_data import get_news_eodhd
        result = get_news_eodhd("AAPL", "2024-01-01", "2024-01-31")
        assert isinstance(result, str)
        assert len(result) > 20

    def test_get_global_news_live(self):
        _skip_if_no_key("EODHD_API_KEY")
        from tradingagents.dataflows.eodhd_data import get_global_news_eodhd
        result = get_global_news_eodhd("2024-01-31", look_back_days=7, limit=5)
        assert isinstance(result, str)
        assert len(result) > 20


# ---------------------------------------------------------------------------
# Reddit — unit
# ---------------------------------------------------------------------------

@pytest.mark.unit
class TestRedditUnit:
    def test_raises_if_feedparser_missing(self, monkeypatch):
        import tradingagents.dataflows.reddit_data as rd
        original = rd.feedparser
        rd.feedparser = None
        try:
            with pytest.raises(ImportError, match="feedparser"):
                rd._feedparser()
        finally:
            rd.feedparser = original

    def test_get_reddit_sentiment_returns_formatted_string(self):
        mock_entry = MagicMock()
        mock_entry.id = "t3_abc123"
        mock_entry.title = "AAPL to the moon"
        mock_entry.summary = "Strong fundamentals, buying calls."
        mock_entry.link = "https://reddit.com/r/wallstreetbets/test"
        mock_entry.published = "Tue, 02 Jan 2024 10:00:00 +0000"
        mock_entry.updated = None

        mock_feed = MagicMock()
        mock_feed.entries = [mock_entry]

        with patch("tradingagents.dataflows.reddit_data.feedparser") as mock_fp:
            mock_fp.parse.return_value = mock_feed
            from tradingagents.dataflows.reddit_data import get_reddit_sentiment
            result = get_reddit_sentiment("AAPL", "2024-01-01", "2024-01-07")

        assert "AAPL" in result
        assert "AAPL to the moon" in result
        assert "wallstreetbets" in result

    def test_get_reddit_sentiment_no_posts(self):
        mock_feed = MagicMock()
        mock_feed.entries = []

        with patch("tradingagents.dataflows.reddit_data.feedparser") as mock_fp:
            mock_fp.parse.return_value = mock_feed
            from tradingagents.dataflows.reddit_data import get_reddit_sentiment
            result = get_reddit_sentiment("AAPL", "2024-01-01", "2024-01-07")

        assert "No Reddit posts found" in result

    def test_posts_outside_date_range_excluded(self):
        mock_entry = MagicMock()
        mock_entry.id = "t3_old"
        mock_entry.title = "Old AAPL post"
        mock_entry.summary = ""
        mock_entry.link = "https://reddit.com/r/stocks/old"
        mock_entry.published = "Mon, 01 Nov 2023 10:00:00 +0000"  # outside range
        mock_entry.updated = None

        mock_feed = MagicMock()
        mock_feed.entries = [mock_entry]

        with patch("tradingagents.dataflows.reddit_data.feedparser") as mock_fp:
            mock_fp.parse.return_value = mock_feed
            from tradingagents.dataflows.reddit_data import get_reddit_sentiment
            result = get_reddit_sentiment("AAPL", "2024-01-01", "2024-01-07")

        assert "No Reddit posts found" in result


# ---------------------------------------------------------------------------
# Reddit — integration
# ---------------------------------------------------------------------------

@pytest.mark.integration
class TestRedditIntegration:
    def test_get_reddit_sentiment_live(self):
        _skip_if_no_key("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET")
        from tradingagents.dataflows.reddit_data import get_reddit_sentiment
        result = get_reddit_sentiment("AAPL", "2024-01-01", "2024-01-31")
        assert isinstance(result, str)
        assert len(result) > 20


# ---------------------------------------------------------------------------
# Twitter — unit
# ---------------------------------------------------------------------------

@pytest.mark.unit
class TestTwitterUnit:
    def test_returns_unavailable_without_bearer_token(self, monkeypatch):
        monkeypatch.delenv("TWITTER_BEARER_TOKEN", raising=False)
        from tradingagents.dataflows.twitter_data import get_twitter_sentiment
        result = get_twitter_sentiment("AAPL", "2024-01-01", "2024-01-07")
        assert "TWITTER_BEARER_TOKEN" in result
        assert "unavailable" in result.lower()

    def test_old_date_range_returns_range_error(self, monkeypatch):
        monkeypatch.setenv("TWITTER_BEARER_TOKEN", "test_token")
        from tradingagents.dataflows.twitter_data import get_twitter_sentiment
        result = get_twitter_sentiment("AAPL", "2024-01-01", "2024-01-07")
        assert "7 days" in result or "out of range" in result

    def test_get_twitter_sentiment_returns_formatted_string(self, monkeypatch):
        monkeypatch.setenv("TWITTER_BEARER_TOKEN", "test_token")
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "data": [
                {
                    "text": "$AAPL looking bullish this week",
                    "created_at": "2024-01-02T10:00:00Z",
                    "public_metrics": {"like_count": 42, "retweet_count": 10},
                }
            ]
        }
        mock_response.raise_for_status = MagicMock()

        # Patch datetime.now so the date range falls within 7 days
        from datetime import datetime, timezone
        from unittest.mock import patch as _patch
        fake_now = datetime(2024, 1, 8, tzinfo=timezone.utc)
        with _patch("tradingagents.dataflows.twitter_data.datetime") as mock_dt:
            mock_dt.strptime.side_effect = lambda *a, **kw: datetime.strptime(*a, **kw)
            mock_dt.now.return_value = fake_now
            with _patch("tradingagents.dataflows.twitter_data.requests.get", return_value=mock_response):
                from tradingagents.dataflows.twitter_data import get_twitter_sentiment
                result = get_twitter_sentiment("AAPL", "2024-01-02", "2024-01-07")

        assert "$AAPL" in result or "AAPL" in result


# ---------------------------------------------------------------------------
# Vendor routing — unit
# ---------------------------------------------------------------------------

@pytest.mark.unit
class TestVendorRouting:
    def test_social_media_category_registered(self):
        from tradingagents.dataflows.interface import TOOLS_CATEGORIES
        assert "social_media" in TOOLS_CATEGORIES
        assert "get_reddit_sentiment" in TOOLS_CATEGORIES["social_media"]["tools"]
        assert "get_twitter_sentiment" in TOOLS_CATEGORIES["social_media"]["tools"]

    def test_all_new_vendors_in_vendor_list(self):
        from tradingagents.dataflows.interface import VENDOR_LIST
        for vendor in ("finnhub", "eodhd", "reddit", "twitter"):
            assert vendor in VENDOR_LIST

    def test_finnhub_registered_for_news(self):
        from tradingagents.dataflows.interface import VENDOR_METHODS
        assert "finnhub" in VENDOR_METHODS["get_news"]
        assert "finnhub" in VENDOR_METHODS["get_global_news"]
        assert "finnhub" in VENDOR_METHODS["get_insider_transactions"]

    def test_eodhd_registered_for_news(self):
        from tradingagents.dataflows.interface import VENDOR_METHODS
        assert "eodhd" in VENDOR_METHODS["get_news"]
        assert "eodhd" in VENDOR_METHODS["get_global_news"]

    def test_reddit_routes_correctly(self, monkeypatch):
        monkeypatch.setenv("REDDIT_CLIENT_ID", "x")
        monkeypatch.setenv("REDDIT_CLIENT_SECRET", "y")
        mock_fn = MagicMock(return_value="reddit result")
        with patch("tradingagents.dataflows.interface.VENDOR_METHODS", {
            "get_reddit_sentiment": {"reddit": mock_fn}
        }), patch("tradingagents.dataflows.interface.TOOLS_CATEGORIES", {
            "social_media": {"tools": ["get_reddit_sentiment"]}
        }), patch("tradingagents.dataflows.interface.get_vendor", return_value="reddit"):
            from tradingagents.dataflows.interface import route_to_vendor
            result = route_to_vendor("get_reddit_sentiment", "AAPL", "2024-01-01", "2024-01-07")
        assert result == "reddit result"

    def test_no_key_raises_value_error_not_silent_failure(self, monkeypatch):
        """Verify missing keys raise ValueError, not return empty string (silent failure is dangerous)."""
        monkeypatch.delenv("FINNHUB_API_KEY", raising=False)
        from tradingagents.dataflows.finnhub_data import _get_client
        with pytest.raises(ValueError):
            _get_client()

        monkeypatch.delenv("EODHD_API_KEY", raising=False)
        from tradingagents.dataflows.eodhd_data import _get_api_key
        with pytest.raises(ValueError):
            _get_api_key()

        # Twitter intentionally soft-fails (returns unavailable string) instead
        # of raising — token is optional, paid tier, and a hard raise would
        # crash the whole graph mid-run when Reddit could carry the slot.
        monkeypatch.delenv("TWITTER_BEARER_TOKEN", raising=False)
        from tradingagents.dataflows.twitter_data import get_twitter_sentiment
        result = get_twitter_sentiment("AAPL", "2024-01-01", "2024-01-07")
        assert "unavailable" in result.lower()


# ---------------------------------------------------------------------------
# Fallback routing — unit
# ---------------------------------------------------------------------------

@pytest.mark.unit
class TestFallbackRouting:
    def test_network_error_falls_through_configured_chain(self, monkeypatch):
        """ConnectionError on the primary falls through to the next vendor in the CONFIGURED chain."""
        import requests as req

        from tradingagents.dataflows.interface import VENDOR_METHODS, route_to_vendor

        primary = MagicMock(side_effect=req.exceptions.ConnectionError("down"))
        fallback = MagicMock(return_value="fallback result")

        with patch.dict(VENDOR_METHODS, {  # noqa: SIM117  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            "get_news": {"primary_vendor": primary, "fallback_vendor": fallback}
        }):
            with patch("tradingagents.dataflows.interface.get_vendor", return_value="primary_vendor,fallback_vendor"):
                with patch("tradingagents.dataflows.interface.get_category_for_method", return_value="news_data"):
                    result = route_to_vendor("get_news", "AAPL", "2024-01-01", "2024-01-07")
        assert result == "fallback result"

    def test_timeout_falls_through_configured_chain(self, monkeypatch):
        """Timeout on the primary falls through to the next vendor in the CONFIGURED chain."""
        import requests as req

        from tradingagents.dataflows.interface import VENDOR_METHODS, route_to_vendor

        primary = MagicMock(side_effect=req.exceptions.Timeout("timeout"))
        fallback = MagicMock(return_value="fallback after timeout")

        with patch.dict(VENDOR_METHODS, {  # noqa: SIM117  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            "get_news": {"primary_vendor": primary, "fallback_vendor": fallback}
        }):
            with patch("tradingagents.dataflows.interface.get_vendor", return_value="primary_vendor,fallback_vendor"):
                with patch("tradingagents.dataflows.interface.get_category_for_method", return_value="news_data"):
                    result = route_to_vendor("get_news", "AAPL", "2024-01-01", "2024-01-07")
        assert result == "fallback after timeout"

    def test_optional_category_all_vendors_fail_returns_string(self, monkeypatch):
        """Optional category (social_media): an exhausted chain degrades to a sentinel string, not an exception."""
        import requests as req

        from tradingagents.dataflows.interface import VENDOR_METHODS, route_to_vendor

        failing = MagicMock(side_effect=req.exceptions.ConnectionError("all down"))

        with patch.dict(VENDOR_METHODS, {  # noqa: SIM117  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            "get_reddit_sentiment": {"vendor_a": failing, "vendor_b": failing}
        }):
            with patch("tradingagents.dataflows.interface.get_vendor", return_value="vendor_a,vendor_b"):
                with patch("tradingagents.dataflows.interface.get_category_for_method", return_value="social_media"):
                    result = route_to_vendor("get_reddit_sentiment", "AAPL", "2024-01-01", "2024-01-07")
        assert isinstance(result, str)
        assert "unavailable" in result.lower() or "failed" in result.lower()

    def test_missing_key_value_error_propagates(self, monkeypatch):
        """ValueError (config error) is NOT swallowed — it propagates immediately."""
        from tradingagents.dataflows.interface import VENDOR_METHODS, route_to_vendor

        raises_value_error = MagicMock(side_effect=ValueError("Missing API key"))

        with patch.dict(VENDOR_METHODS, {  # noqa: SIM117  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            "get_news": {"vendor_a": raises_value_error}
        }):
            with patch("tradingagents.dataflows.interface.get_vendor", return_value="vendor_a"):
                with patch("tradingagents.dataflows.interface.get_category_for_method", return_value="news_data"):
                    with pytest.raises(ValueError, match="Missing API key"):
                        route_to_vendor("get_news", "AAPL", "2024-01-01", "2024-01-07")


# ---------------------------------------------------------------------------
# FinnHub error handling — unit
# ---------------------------------------------------------------------------

@pytest.mark.unit
class TestFinnHubErrorHandling:
    def test_network_error_returns_string(self, monkeypatch):
        monkeypatch.setenv("FINNHUB_API_KEY", "test_key")
        mock_client = MagicMock()
        mock_client.company_news.side_effect = Exception("Network error")
        with patch("tradingagents.dataflows.finnhub_data._get_client", return_value=mock_client):
            from tradingagents.dataflows.finnhub_data import get_news_finnhub
            result = get_news_finnhub("AAPL", "2024-01-01", "2024-01-07")
        assert isinstance(result, str)
        assert "unavailable" in result.lower()

    def test_value_error_propagates(self, monkeypatch):
        monkeypatch.delenv("FINNHUB_API_KEY", raising=False)
        from tradingagents.dataflows.finnhub_data import get_news_finnhub
        with pytest.raises(ValueError):
            get_news_finnhub("AAPL", "2024-01-01", "2024-01-07")

    def test_insider_network_error_returns_string(self, monkeypatch):
        monkeypatch.setenv("FINNHUB_API_KEY", "test_key")
        mock_client = MagicMock()
        mock_client.stock_insider_transactions.side_effect = Exception("HTTP 503")
        with patch("tradingagents.dataflows.finnhub_data._get_client", return_value=mock_client):
            from tradingagents.dataflows.finnhub_data import get_insider_transactions_finnhub
            result = get_insider_transactions_finnhub("AAPL")
        assert isinstance(result, str)
        assert "unavailable" in result.lower()


# ---------------------------------------------------------------------------
# EODHD error handling — unit
# ---------------------------------------------------------------------------

@pytest.mark.unit
class TestEODHDErrorHandling:
    def test_timeout_returns_string(self, monkeypatch):
        import requests as req
        monkeypatch.setenv("EODHD_API_KEY", "test_key")
        with patch("tradingagents.dataflows.eodhd_data.requests.get", side_effect=req.exceptions.Timeout("timed out")):
            from tradingagents.dataflows.eodhd_data import get_news_eodhd
            with pytest.raises(req.exceptions.Timeout):
                get_news_eodhd("AAPL", "2024-01-01", "2024-01-07")

    def test_requests_have_timeout_param(self, monkeypatch):
        """Verify requests.get is always called with timeout kwarg."""
        monkeypatch.setenv("EODHD_API_KEY", "test_key")
        mock_response = MagicMock()
        mock_response.json.return_value = []
        mock_response.raise_for_status = MagicMock()
        with patch("tradingagents.dataflows.eodhd_data.requests.get", return_value=mock_response) as mock_get:
            from tradingagents.dataflows.eodhd_data import get_news_eodhd
            get_news_eodhd("AAPL", "2024-01-01", "2024-01-07")
        call_kwargs = mock_get.call_args[1]
        assert "timeout" in call_kwargs
        assert call_kwargs["timeout"] == 15


# ---------------------------------------------------------------------------
# Reddit thread enrichment — unit
# ---------------------------------------------------------------------------

@pytest.mark.unit
class TestRedditThreadFetch:
    def test_fetch_thread_returns_selftext_and_comments(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        mock_resp.json.return_value = [
            {"data": {"children": [{"data": {
                "selftext": "This is the full post body about AAPL.",
                "score": 1500,
                "upvote_ratio": 0.92,
            }}]}},
            {"data": {"children": [
                {"kind": "t1", "data": {"body": "Great analysis!", "score": 200, "author": "user1"}},
                {"kind": "t1", "data": {"body": "Disagree, bearish.", "score": 50, "author": "user2"}},
            ]}},
        ]
        with patch("tradingagents.dataflows.reddit_data.requests.get", return_value=mock_resp):  # noqa: SIM117  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            with patch("tradingagents.dataflows.reddit_data.time.sleep"):
                from tradingagents.dataflows.reddit_data import _fetch_thread
                result = _fetch_thread("https://reddit.com/r/stocks/test")
        assert result is not None
        assert "full post body" in result["selftext"]
        assert result["score"] == 1500
        assert result["upvote_ratio"] == 0.92
        assert len(result["top_comments"]) == 2
        assert result["top_comments"][0]["score"] == 200  # sorted by score

    def test_fetch_thread_returns_none_on_network_error(self):
        import requests as req
        with patch("tradingagents.dataflows.reddit_data.requests.get", side_effect=req.exceptions.ConnectionError("down")):  # noqa: SIM117  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            with patch("tradingagents.dataflows.reddit_data.time.sleep"):
                from tradingagents.dataflows.reddit_data import _fetch_thread
                result = _fetch_thread("https://reddit.com/r/stocks/test")
        assert result is None

    def test_fetch_thread_truncates_long_selftext(self):
        long_text = "A" * 1000
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        mock_resp.json.return_value = [
            {"data": {"children": [{"data": {
                "selftext": long_text,
                "score": 100,
                "upvote_ratio": 0.8,
            }}]}},
            {"data": {"children": []}},
        ]
        with patch("tradingagents.dataflows.reddit_data.requests.get", return_value=mock_resp):  # noqa: SIM117  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            with patch("tradingagents.dataflows.reddit_data.time.sleep"):
                from tradingagents.dataflows.reddit_data import _fetch_thread
                result = _fetch_thread("https://reddit.com/r/stocks/test")
        assert len(result["selftext"]) == 500

    def test_get_reddit_sentiment_with_enrich_threads(self):
        mock_entry = MagicMock()
        mock_entry.id = "t3_abc"
        mock_entry.title = "AAPL bull thesis"
        mock_entry.summary = "Short preview"
        mock_entry.link = "https://reddit.com/r/stocks/aapl"
        mock_entry.published = "Tue, 02 Jan 2024 10:00:00 +0000"
        mock_entry.updated = None

        mock_feed = MagicMock()
        mock_feed.entries = [mock_entry]

        thread_data = {
            "selftext": "Full post body here.",
            "score": 500,
            "upvote_ratio": 0.88,
            "top_comments": [{"body": "Good call", "score": 30, "author": "u1"}],
        }

        with patch("tradingagents.dataflows.reddit_data.feedparser") as mock_fp:
            mock_fp.parse.return_value = mock_feed
            with patch("tradingagents.dataflows.reddit_data._fetch_thread", return_value=thread_data):
                from tradingagents.dataflows.reddit_data import get_reddit_sentiment
                result = get_reddit_sentiment("AAPL", "2024-01-01", "2024-01-07", enrich_threads=True)

        assert "Full post body here." in result
        assert "Good call" in result
        assert "500" in result  # score shown in header

    def test_enrich_false_skips_thread_fetch(self):
        mock_entry = MagicMock()
        mock_entry.id = "t3_xyz"
        mock_entry.title = "AAPL post"
        mock_entry.summary = "Preview only"
        mock_entry.link = "https://reddit.com/r/stocks/xyz"
        mock_entry.published = "Tue, 02 Jan 2024 10:00:00 +0000"
        mock_entry.updated = None

        mock_feed = MagicMock()
        mock_feed.entries = [mock_entry]

        with patch("tradingagents.dataflows.reddit_data.feedparser") as mock_fp:
            mock_fp.parse.return_value = mock_feed
            with patch("tradingagents.dataflows.reddit_data._fetch_thread") as mock_ft:
                from tradingagents.dataflows.reddit_data import get_reddit_sentiment
                get_reddit_sentiment("AAPL", "2024-01-01", "2024-01-07", enrich_threads=False)

        mock_ft.assert_not_called()


# ---------------------------------------------------------------------------
# Reddit (PRAW) — unit
# ---------------------------------------------------------------------------

def _mk_praw_submission(
    sid: str,
    title: str,
    score: int,
    ratio: float,
    selftext: str,
    permalink: str,
    created_utc: float,
    comments: list | None = None,
):
    """Build a MagicMock submission shaped like a praw.models.Submission."""
    sub = MagicMock()
    sub.id = sid
    sub.title = title
    sub.score = score
    sub.upvote_ratio = ratio
    sub.selftext = selftext
    sub.permalink = permalink
    sub.created_utc = created_utc

    comment_mocks = []
    for c in comments or []:
        cm = MagicMock()
        cm.body = c["body"]
        cm.score = c["score"]
        cm.author = c["author"]
        comment_mocks.append(cm)

    sub.comments = MagicMock()
    sub.comments.replace_more = MagicMock()
    sub.comments.__iter__ = lambda self: iter(comment_mocks)
    return sub


@pytest.mark.unit
class TestRedditPrawUnit:
    def test_praw_unavailable_without_credentials(self, monkeypatch):
        monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
        monkeypatch.delenv("REDDIT_CLIENT_SECRET", raising=False)
        from tradingagents.dataflows.reddit_praw import RedditPrawUnavailable, _get_client
        with pytest.raises(RedditPrawUnavailable, match="REDDIT_CLIENT_ID"):
            _get_client()

    def test_returns_formatted_string(self, monkeypatch):
        monkeypatch.setenv("REDDIT_CLIENT_ID", "id")
        monkeypatch.setenv("REDDIT_CLIENT_SECRET", "secret")

        # 2024-01-02 12:00 UTC
        created = datetime(2024, 1, 2, 12, 0, tzinfo=timezone.utc).timestamp()
        submission = _mk_praw_submission(
            sid="abc",
            title="AAPL to the moon",
            score=1500,
            ratio=0.92,
            selftext="Strong fundamentals, buying calls.",
            permalink="/r/wallstreetbets/comments/abc/aapl/",
            created_utc=created,
            comments=[
                {"body": "Great analysis!", "score": 200, "author": "user1"},
                {"body": "Disagree, bearish.", "score": 50, "author": "user2"},
            ],
        )

        mock_reddit = MagicMock()
        # Only the first subreddit returns posts; rest are empty.
        def search_side_effect(*_args, **_kw):
            return iter([submission])
        wsb_sub = MagicMock()
        wsb_sub.search = MagicMock(side_effect=search_side_effect)
        empty_sub = MagicMock()
        empty_sub.search = MagicMock(return_value=iter([]))
        mock_reddit.subreddit.side_effect = lambda name: (
            wsb_sub if name == "wallstreetbets" else empty_sub
        )

        with patch("tradingagents.dataflows.reddit_praw._get_client", return_value=mock_reddit):
            from tradingagents.dataflows.reddit_praw import get_reddit_sentiment
            result = get_reddit_sentiment("AAPL", "2024-01-01", "2024-01-07")

        assert "AAPL to the moon" in result
        assert "wallstreetbets" in result
        assert "1500" in result
        assert "92%" in result
        assert "Great analysis!" in result
        assert "https://www.reddit.com/r/wallstreetbets/comments/abc/aapl/" in result

    def test_no_posts_returns_no_posts_message(self, monkeypatch):
        monkeypatch.setenv("REDDIT_CLIENT_ID", "id")
        monkeypatch.setenv("REDDIT_CLIENT_SECRET", "secret")

        mock_reddit = MagicMock()
        empty_sub = MagicMock()
        empty_sub.search = MagicMock(return_value=iter([]))
        mock_reddit.subreddit.return_value = empty_sub

        with patch("tradingagents.dataflows.reddit_praw._get_client", return_value=mock_reddit):
            from tradingagents.dataflows.reddit_praw import get_reddit_sentiment
            result = get_reddit_sentiment("AAPL", "2024-01-01", "2024-01-07")
        assert "No Reddit posts found" in result

    def test_posts_outside_date_range_excluded(self, monkeypatch):
        monkeypatch.setenv("REDDIT_CLIENT_ID", "id")
        monkeypatch.setenv("REDDIT_CLIENT_SECRET", "secret")

        # Outside window: 2023-11-01
        created = datetime(2023, 11, 1, tzinfo=timezone.utc).timestamp()
        old_post = _mk_praw_submission(
            sid="old",
            title="Old AAPL",
            score=10,
            ratio=0.5,
            selftext="",
            permalink="/r/stocks/comments/old/x/",
            created_utc=created,
        )
        mock_reddit = MagicMock()
        sub_mock = MagicMock()
        sub_mock.search = MagicMock(return_value=iter([old_post]))
        mock_reddit.subreddit.return_value = sub_mock

        with patch("tradingagents.dataflows.reddit_praw._get_client", return_value=mock_reddit):
            from tradingagents.dataflows.reddit_praw import get_reddit_sentiment
            result = get_reddit_sentiment("AAPL", "2024-01-01", "2024-01-07")
        assert "No Reddit posts found" in result

    def test_search_failure_per_subreddit_does_not_crash(self, monkeypatch):
        monkeypatch.setenv("REDDIT_CLIENT_ID", "id")
        monkeypatch.setenv("REDDIT_CLIENT_SECRET", "secret")

        from tradingagents.dataflows.reddit_praw import PrawcoreException

        created = datetime(2024, 1, 2, tzinfo=timezone.utc).timestamp()
        good = _mk_praw_submission(
            sid="g1", title="AAPL ok", score=50, ratio=0.7,
            selftext="", permalink="/r/stocks/comments/g1/x/", created_utc=created,
        )

        mock_reddit = MagicMock()
        def subreddit_factory(name):
            s = MagicMock()
            if name == "wallstreetbets":
                s.search = MagicMock(side_effect=PrawcoreException("rate limited"))
            else:
                s.search = MagicMock(return_value=iter([good]) if name == "stocks" else iter([]))
            return s
        mock_reddit.subreddit.side_effect = subreddit_factory

        with patch("tradingagents.dataflows.reddit_praw._get_client", return_value=mock_reddit):
            from tradingagents.dataflows.reddit_praw import get_reddit_sentiment
            result = get_reddit_sentiment("AAPL", "2024-01-01", "2024-01-07")
        # Result still rendered from the surviving subreddit.
        assert "AAPL ok" in result

    def test_all_subreddits_fail_raises_to_trigger_fallback(self, monkeypatch):
        """When every subreddit search fails, raise so route_to_vendor falls through."""
        monkeypatch.setenv("REDDIT_CLIENT_ID", "id")
        monkeypatch.setenv("REDDIT_CLIENT_SECRET", "secret")

        from tradingagents.dataflows.reddit_praw import PrawcoreException

        mock_reddit = MagicMock()
        bad_sub = MagicMock()
        bad_sub.search = MagicMock(side_effect=PrawcoreException("401 Unauthorized"))
        mock_reddit.subreddit.return_value = bad_sub

        with patch("tradingagents.dataflows.reddit_praw._get_client", return_value=mock_reddit):
            from tradingagents.dataflows.reddit_praw import get_reddit_sentiment
            with pytest.raises(PrawcoreException):
                get_reddit_sentiment("AAPL", "2024-01-01", "2024-01-07")

    def test_comment_fetch_failure_still_renders_post(self, monkeypatch):
        monkeypatch.setenv("REDDIT_CLIENT_ID", "id")
        monkeypatch.setenv("REDDIT_CLIENT_SECRET", "secret")

        created = datetime(2024, 1, 2, tzinfo=timezone.utc).timestamp()
        sub = _mk_praw_submission(
            sid="c1", title="AAPL discuss", score=100, ratio=0.8,
            selftext="Some body", permalink="/r/stocks/comments/c1/x/", created_utc=created,
        )
        # Force replace_more to blow up.
        sub.comments.replace_more = MagicMock(side_effect=RuntimeError("boom"))

        mock_reddit = MagicMock()
        sub_mock = MagicMock()
        sub_mock.search = MagicMock(side_effect=lambda *a, **k: iter([sub]))
        mock_reddit.subreddit.return_value = sub_mock

        with patch("tradingagents.dataflows.reddit_praw._get_client", return_value=mock_reddit):
            from tradingagents.dataflows.reddit_praw import get_reddit_sentiment
            result = get_reddit_sentiment("AAPL", "2024-01-01", "2024-01-07")
        assert "AAPL discuss" in result
        # No crash, just no comments rendered.
        assert "**Top comments:**" not in result


# ---------------------------------------------------------------------------
# Vendor routing — PRAW + RSS fallback
# ---------------------------------------------------------------------------

@pytest.mark.unit
class TestRedditPrawRouting:
    def test_praw_registered_for_reddit_sentiment(self):
        from tradingagents.dataflows.interface import VENDOR_METHODS
        assert "reddit_praw" in VENDOR_METHODS["get_reddit_sentiment"]
        assert "reddit" in VENDOR_METHODS["get_reddit_sentiment"]

    def test_praw_in_vendor_list(self):
        from tradingagents.dataflows.interface import VENDOR_LIST
        assert "reddit_praw" in VENDOR_LIST

    def test_praw_failure_falls_back_to_rss(self):
        import requests as req

        from tradingagents.dataflows.interface import VENDOR_METHODS, route_to_vendor

        praw_fn = MagicMock(side_effect=req.exceptions.ConnectionError("praw down"))
        rss_fn = MagicMock(return_value="rss result")

        with patch.dict(VENDOR_METHODS, {  # noqa: SIM117  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            "get_reddit_sentiment": {"reddit_praw": praw_fn, "reddit": rss_fn}
        }):
            with patch("tradingagents.dataflows.interface.get_vendor", return_value="reddit_praw, reddit"):
                with patch("tradingagents.dataflows.interface.get_category_for_method", return_value="social_media"):
                    result = route_to_vendor("get_reddit_sentiment", "AAPL", "2024-01-01", "2024-01-07")
        assert result == "rss result"
        praw_fn.assert_called_once()
        rss_fn.assert_called_once()

    def test_praw_missing_creds_falls_back_to_rss(self):
        """Missing optional PRAW creds must not abort the whole social analyst."""
        from tradingagents.dataflows.interface import VENDOR_METHODS, route_to_vendor
        from tradingagents.dataflows.reddit_praw import RedditPrawUnavailable

        praw_fn = MagicMock(side_effect=RedditPrawUnavailable("REDDIT_CLIENT_ID required"))
        rss_fn = MagicMock(return_value="rss result")

        with patch.dict(VENDOR_METHODS, {  # noqa: SIM117  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            "get_reddit_sentiment": {"reddit_praw": praw_fn, "reddit": rss_fn}
        }):
            with patch("tradingagents.dataflows.interface.get_vendor", return_value="reddit_praw, reddit"):
                with patch("tradingagents.dataflows.interface.get_category_for_method", return_value="social_media"):
                    result = route_to_vendor("get_reddit_sentiment", "AAPL", "2024-01-01", "2024-01-07")

        assert result == "rss result"
        praw_fn.assert_called_once()
        rss_fn.assert_called_once()
