import logging
import os
from datetime import datetime, timedelta, timezone

import requests

logger = logging.getLogger(__name__)


_UNAVAILABLE_MSG = (
    "Twitter/X sentiment unavailable: TWITTER_BEARER_TOKEN not set. "
    "X/Twitter requires a paid API tier. "
    "Skipping Twitter — proceed using Reddit sentiment and other available sources."
)


def get_twitter_sentiment(ticker: str, start_date: str, end_date: str) -> str:
    token = os.getenv("TWITTER_BEARER_TOKEN")
    if not token:
        return _UNAVAILABLE_MSG

    start_dt = datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    end_dt = datetime.strptime(end_date, "%Y-%m-%d").replace(hour=23, minute=59, tzinfo=timezone.utc)

    now = datetime.now(timezone.utc)
    if start_dt < now - timedelta(days=7):
        return (
            f"Twitter search only covers the last 7 days on the Basic API tier. "
            f"Requested range {start_date} to {end_date} is out of range."
        )

    headers = {"Authorization": f"Bearer {token}"}
    params = {
        "query": f"${ticker} lang:en -is:retweet",
        "start_time": start_dt.isoformat(),
        "end_time": end_dt.isoformat(),
        "max_results": 20,
        "tweet.fields": "created_at,public_metrics,text",
    }

    try:
        response = requests.get(
            "https://api.twitter.com/2/tweets/search/recent",
            headers=headers,
            params=params,
            timeout=20,
        )
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as e:
        logger.warning("Twitter API call failed for %s: %s", ticker, e)
        return (
            f"Twitter/X sentiment unavailable for {ticker}: API error ({type(e).__name__}). "
            "Proceed using Reddit sentiment and other available sources."
        )

    tweets = data.get("data", [])
    if not tweets:
        return f"No tweets found for ${ticker} between {start_date} and {end_date}"

    lines = [f"## ${ticker} Twitter/X Sentiment, from {start_date} to {end_date}:\n"]
    lines.append(f"Found {len(tweets)} tweets\n")

    for tweet in tweets:
        metrics = tweet.get("public_metrics", {})
        created = tweet.get("created_at", "")[:10]
        lines.append(f"**{created}** | likes: {metrics.get('like_count', 0)} | retweets: {metrics.get('retweet_count', 0)}")
        lines.append(tweet.get("text", ""))
        lines.append("")

    total_likes = sum(t.get("public_metrics", {}).get("like_count", 0) for t in tweets)
    lines.append(f"**Summary:** {len(tweets)} tweets, {total_likes} total likes")

    return "\n".join(lines)
