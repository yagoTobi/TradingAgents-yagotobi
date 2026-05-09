import os
import requests
from datetime import datetime, timedelta


EODHD_BASE_URL = "https://eodhd.com/api"


def _get_api_key() -> str:
    api_key = os.getenv("EODHD_API_KEY")
    if not api_key:
        raise ValueError("EODHD_API_KEY environment variable is not set.")
    return api_key


def get_news_eodhd(ticker: str, start_date: str, end_date: str) -> str:
    api_key = _get_api_key()
    params = {
        "s": ticker,
        "from": start_date,
        "to": end_date,
        "limit": 20,
        "api_token": api_key,
        "fmt": "json",
    }
    response = requests.get(f"{EODHD_BASE_URL}/news", params=params, timeout=15)
    response.raise_for_status()
    articles = response.json()

    if not articles:
        return f"No news found for {ticker} between {start_date} and {end_date}"

    lines = [f"## {ticker} News (EODHD), from {start_date} to {end_date}:\n"]
    for article in articles:
        lines.append(f"### {article.get('title', 'No title')} (source: {article.get('source', 'Unknown')}, {article.get('date', '')})")
        content = article.get("content", "")
        if content:
            lines.append(content[:300] + ("..." if len(content) > 300 else ""))
        url = article.get("link", "")
        if url:
            lines.append(f"Link: {url}")
        lines.append("")

    return "\n".join(lines)


def get_global_news_eodhd(curr_date: str, look_back_days: int = 7, limit: int = 10) -> str:
    api_key = _get_api_key()
    curr_dt = datetime.strptime(curr_date, "%Y-%m-%d")
    start_dt = curr_dt - timedelta(days=look_back_days)
    start_date = start_dt.strftime("%Y-%m-%d")

    params = {
        "from": start_date,
        "to": curr_date,
        "limit": limit,
        "api_token": api_key,
        "fmt": "json",
    }
    response = requests.get(f"{EODHD_BASE_URL}/news", params=params, timeout=15)
    response.raise_for_status()
    articles = response.json()

    if not articles:
        return f"No global news found for {curr_date}"

    lines = [f"## Global Market News (EODHD), from {start_date} to {curr_date}:\n"]
    for article in articles:
        lines.append(f"### {article.get('title', 'No title')} (source: {article.get('source', 'Unknown')}, {article.get('date', '')})")
        content = article.get("content", "")
        if content:
            lines.append(content[:300] + ("..." if len(content) > 300 else ""))
        url = article.get("link", "")
        if url:
            lines.append(f"Link: {url}")
        lines.append("")

    return "\n".join(lines)
