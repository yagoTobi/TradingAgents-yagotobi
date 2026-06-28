"""Reddit sentiment via PRAW (script app, read-only).

Replaces the RSS-then-`.json`-enrich two-step in `reddit_data.py` with a single
authenticated PRAW call per subreddit. Score / upvote ratio / comments come
back natively, no second request, no UA spoofing, proper rate limiting.

RSS module is kept as a fallback vendor — see `route_to_vendor`.
"""

import os
from datetime import datetime, timezone

try:
    import praw
    from prawcore.exceptions import PrawcoreException
except ImportError:
    praw = None
    PrawcoreException = Exception


class RedditPrawUnavailable(RuntimeError):
    """PRAW cannot be used in this environment; try the next Reddit vendor."""


SUBREDDITS = ["wallstreetbets", "stocks", "investing", "StockMarket"]

_POSTS_PER_SUB = 25
_MAX_POSTS_RENDERED = 15
_TOP_COMMENTS = 5
_SELFTEXT_TRUNC = 500
_COMMENT_TRUNC = 300


def _get_client():
    """Build a read-only PRAW client. Raises when creds are missing."""
    if praw is None:
        raise RedditPrawUnavailable("praw is required. Run: pip install praw")

    client_id = os.getenv("REDDIT_CLIENT_ID")
    client_secret = os.getenv("REDDIT_CLIENT_SECRET")
    user_agent = os.getenv("REDDIT_USER_AGENT", "tradingagents/1.0")

    if not client_id or not client_secret:
        raise RedditPrawUnavailable(
            "REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET are required for the praw vendor"
        )

    reddit = praw.Reddit(
        client_id=client_id,
        client_secret=client_secret,
        user_agent=user_agent,
        check_for_async=False,
    )
    reddit.read_only = True
    return reddit


def _top_comments(submission) -> list[dict]:
    """Return up to N top-scored top-level comments. Tolerant of fetch errors."""
    try:
        submission.comments.replace_more(limit=0)
        comments = []
        for c in submission.comments:
            body = getattr(c, "body", "")
            if not body:
                continue
            comments.append({
                "author": str(getattr(c, "author", "") or "[deleted]"),
                "body": body[:_COMMENT_TRUNC],
                "score": int(getattr(c, "score", 0) or 0),
            })
        comments.sort(key=lambda x: x["score"], reverse=True)
        return comments[:_TOP_COMMENTS]
    except Exception:
        return []


def get_reddit_sentiment(ticker: str, start_date: str, end_date: str) -> str:
    """Fetch top posts mentioning `ticker` across configured subreddits via PRAW.

    Date range is inclusive. Posts outside the window are filtered out
    in-memory after the search call.
    """
    reddit = _get_client()

    start_dt = datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    end_dt = datetime.strptime(end_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)

    posts = []
    seen_ids = set()
    query = f"${ticker} OR {ticker} stock"
    sub_failures = 0
    last_error: Exception | None = None

    for sub_name in SUBREDDITS:
        try:
            subreddit = reddit.subreddit(sub_name)
            results = subreddit.search(
                query,
                sort="top",
                time_filter="month",
                limit=_POSTS_PER_SUB,
            )
            for submission in results:
                if submission.id in seen_ids:
                    continue
                seen_ids.add(submission.id)

                created = datetime.fromtimestamp(
                    submission.created_utc, tz=timezone.utc
                )
                if not (start_dt <= created <= end_dt):
                    continue

                posts.append({
                    "title": submission.title,
                    "subreddit": sub_name,
                    "date": created.strftime("%Y-%m-%d"),
                    "link": f"https://www.reddit.com{submission.permalink}",
                    "selftext": (submission.selftext or "")[:_SELFTEXT_TRUNC],
                    "score": int(submission.score or 0),
                    "upvote_ratio": float(submission.upvote_ratio or 0),
                    "_submission": submission,
                })
        except PrawcoreException as e:
            sub_failures += 1
            last_error = e
        except Exception as e:
            sub_failures += 1
            last_error = e

    # If every subreddit failed (auth, rate limit, network), surface the error
    # so route_to_vendor can fall through to the RSS vendor. Returning a
    # benign "no posts" string here would mask the failure and break fallback.
    if sub_failures == len(SUBREDDITS) and last_error is not None:
        raise last_error

    if not posts:
        return f"No Reddit posts found for {ticker} between {start_date} and {end_date}"

    posts.sort(key=lambda p: p["score"], reverse=True)

    for post in posts[:5]:
        post["top_comments"] = _top_comments(post["_submission"])

    lines = [f"## {ticker} Reddit Sentiment, from {start_date} to {end_date}:\n"]
    lines.append(f"Found {len(posts)} posts across r/{', r/'.join(SUBREDDITS)}\n")

    for post in posts[:_MAX_POSTS_RENDERED]:
        score_str = f", score: {post['score']}"
        ratio_str = f", upvote ratio: {post['upvote_ratio']:.0%}"
        lines.append(
            f"### [{post['subreddit']}] {post['title']} ({post['date']}{score_str}{ratio_str})"
        )
        if post["selftext"]:
            trailer = "..." if len(post["selftext"]) == _SELFTEXT_TRUNC else ""
            lines.append(post["selftext"] + trailer)
        comments = post.get("top_comments") or []
        if comments:
            lines.append("**Top comments:**")
            for c in comments:
                lines.append(f"- [{c['author']}] {c['body']}")
        lines.append(f"Link: {post['link']}")
        lines.append("")

    lines.append(f"**Summary:** {len(posts)} posts retrieved")
    return "\n".join(lines)
