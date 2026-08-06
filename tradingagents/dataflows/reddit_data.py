import os
import socket
import time
from datetime import datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser

import requests


class _MLStripper(HTMLParser):
    def __init__(self):
        super().__init__()
        self._parts = []

    def handle_data(self, d):
        self._parts.append(d)

    def get_text(self):
        return " ".join(self._parts).strip()


def _strip_html(text: str) -> str:
    s = _MLStripper()
    s.feed(text)
    return s.get_text()

try:
    import feedparser
except ImportError:
    feedparser = None


SUBREDDITS = ["wallstreetbets", "stocks", "investing", "StockMarket"]

HEADERS = {"User-Agent": os.getenv("REDDIT_USER_AGENT", "tradingagents/1.0")}

_THREAD_HEADERS = {
    "User-Agent": os.getenv("REDDIT_USER_AGENT", "tradingagents/1.0"),
    "Accept": "application/json",
}
_THREAD_DELAY = 1.0


def _feedparser():
    if feedparser is None:
        raise ImportError("feedparser is required for RSS-based Reddit access. Run: pip install feedparser")
    return feedparser


def _parse_date(entry) -> datetime | None:
    for attr in ("published", "updated"):
        val = getattr(entry, attr, None)
        if val:
            try:
                return parsedate_to_datetime(val).replace(tzinfo=None)
            except Exception:
                pass
    return None


def _fetch_thread(post_url: str) -> dict | None:
    """Fetch full selftext + top comments for a Reddit post via the .json endpoint."""
    url = post_url.rstrip("/") + ".json?limit=10&sort=top"
    try:
        resp = requests.get(url, headers=_THREAD_HEADERS, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        post_data = data[0]["data"]["children"][0]["data"]
        comments = [
            {
                "body": c["data"].get("body", "")[:300],
                "score": c["data"].get("score", 0),
                "author": c["data"].get("author", ""),
            }
            for c in data[1]["data"]["children"]
            if c["kind"] == "t1"
        ]
        comments.sort(key=lambda x: x["score"], reverse=True)
        return {
            "selftext": post_data.get("selftext", "")[:500],
            "score": post_data.get("score", 0),
            "upvote_ratio": post_data.get("upvote_ratio", 0),
            "top_comments": comments[:10],
        }
    except Exception:
        return None
    finally:
        time.sleep(_THREAD_DELAY)


def get_reddit_sentiment(ticker: str, start_date: str, end_date: str, enrich_threads: bool = True) -> str:
    fp = _feedparser()
    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date, "%Y-%m-%d")

    posts = []
    seen_ids = set()

    for subreddit in SUBREDDITS:
        url = (
            f"https://www.reddit.com/r/{subreddit}/search.rss"
            f"?q=%24{ticker}+OR+{ticker}+stock"
            f"&sort=top&t=month&restrict_sr=1"
        )
        try:
            socket.setdefaulttimeout(15)
            feed = fp.parse(url, request_headers=HEADERS)
        except Exception:
            continue
        finally:
            socket.setdefaulttimeout(None)

        for entry in feed.entries:
            post_id = getattr(entry, "id", entry.get("link", ""))
            if post_id in seen_ids:
                continue
            seen_ids.add(post_id)

            post_dt = _parse_date(entry)
            if post_dt and not (start_dt <= post_dt <= end_dt):
                continue

            posts.append({
                "title": getattr(entry, "title", "No title"),
                "summary": _strip_html(getattr(entry, "summary", ""))[:200],
                "link": getattr(entry, "link", ""),
                "subreddit": subreddit,
                "date": post_dt.strftime("%Y-%m-%d") if post_dt else "unknown",
                "selftext": None,
                "score": None,
                "upvote_ratio": None,
                "top_comments": None,
            })

    if not posts:
        return f"No Reddit posts found for {ticker} between {start_date} and {end_date}"

    if enrich_threads:
        for post in posts[:5]:
            if post["link"]:
                thread = _fetch_thread(post["link"])
                if thread:
                    post["selftext"] = thread["selftext"]
                    post["score"] = thread["score"]
                    post["upvote_ratio"] = thread["upvote_ratio"]
                    post["top_comments"] = thread["top_comments"]

    lines = [f"## {ticker} Reddit Sentiment, from {start_date} to {end_date}:\n"]
    lines.append(f"Found {len(posts)} posts across r/{', r/'.join(SUBREDDITS)}\n")

    for post in posts[:15]:
        score_str = f", score: {post['score']}" if post["score"] is not None else ""
        ratio_str = f", upvote ratio: {post['upvote_ratio']:.0%}" if post["upvote_ratio"] is not None else ""
        lines.append(f"### [{post['subreddit']}] {post['title']} ({post['date']}{score_str}{ratio_str})")
        if post["selftext"]:
            lines.append(post["selftext"] + ("..." if len(post["selftext"]) == 500 else ""))
        elif post["summary"]:
            lines.append(post["summary"] + ("..." if len(post["summary"]) == 200 else ""))
        if post["top_comments"]:
            lines.append("**Top comments:**")
            for comment in post["top_comments"][:5]:
                lines.append(f"- [{comment['author']}] {comment['body']}")
        lines.append(f"Link: {post['link']}")
        lines.append("")

    lines.append(f"**Summary:** {len(posts)} posts retrieved")

    return "\n".join(lines)
