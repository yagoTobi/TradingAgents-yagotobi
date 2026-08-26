import os
from datetime import datetime, timedelta

import requests

_BASE_URL = "https://finnhub.io/api/v1"
_TIMEOUT_SECONDS = 20


def _get_api_key() -> str:
    api_key = os.getenv("FINNHUB_API_KEY")
    if not api_key:
        raise ValueError("FINNHUB_API_KEY environment variable is not set.")
    return api_key


def _get_json(path: str, **params):
    response = requests.get(
        f"{_BASE_URL}/{path}",
        params={**params, "token": _get_api_key()},
        timeout=_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response.json()


def _request_failure(exc: requests.RequestException) -> str:
    """Describe a failed Finnhub request without exposing its token-bearing URL."""
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return f"HTTP {exc.response.status_code}"
    return type(exc).__name__


def get_news_finnhub(ticker: str, start_date: str, end_date: str) -> str:
    try:
        news = _get_json(
            "company-news",
            symbol=ticker,
            **{"from": start_date, "to": end_date},
        )
    except ValueError:
        raise
    except requests.RequestException as exc:
        return f"FinnHub news unavailable for {ticker}: {_request_failure(exc)}"
    except Exception as e:
        return f"FinnHub news unavailable for {ticker}: {e}"

    if not news:
        return f"No news found for {ticker} between {start_date} and {end_date}"

    lines = [f"## {ticker} News (FinnHub), from {start_date} to {end_date}:\n"]
    for article in news[:20]:
        dt = datetime.fromtimestamp(article.get("datetime", 0)).strftime("%Y-%m-%d")
        lines.append(f"### {article.get('headline', 'No title')} (source: {article.get('source', 'Unknown')}, {dt})")
        summary = article.get("summary", "")
        if summary:
            lines.append(summary)
        url = article.get("url", "")
        if url:
            lines.append(f"Link: {url}")
        lines.append("")

    return "\n".join(lines)


def get_global_news_finnhub(curr_date: str, look_back_days: int = 7, limit: int = 10) -> str:
    try:
        news = _get_json("news", category="general", minId=0)
    except ValueError:
        raise
    except requests.RequestException as exc:
        return f"FinnHub global news unavailable for {curr_date}: {_request_failure(exc)}"
    except Exception as e:
        return f"FinnHub global news unavailable for {curr_date}: {e}"

    if not news:
        return f"No global news found for {curr_date}"

    curr_dt = datetime.strptime(curr_date, "%Y-%m-%d")
    start_dt = curr_dt - timedelta(days=look_back_days)
    start_date = start_dt.strftime("%Y-%m-%d")

    lines = [f"## Global Market News (FinnHub), from {start_date} to {curr_date}:\n"]
    count = 0
    for article in news:
        article_dt = datetime.fromtimestamp(article.get("datetime", 0))
        if article_dt > curr_dt + timedelta(days=1):
            continue
        dt_str = article_dt.strftime("%Y-%m-%d")
        lines.append(f"### {article.get('headline', 'No title')} (source: {article.get('source', 'Unknown')}, {dt_str})")
        summary = article.get("summary", "")
        if summary:
            lines.append(summary)
        url = article.get("url", "")
        if url:
            lines.append(f"Link: {url}")
        lines.append("")
        count += 1
        if count >= limit:
            break

    return "\n".join(lines)


def get_insider_transactions_finnhub(ticker: str) -> str:
    try:
        data = _get_json("stock/insider-transactions", symbol=ticker)
    except ValueError:
        raise
    except requests.RequestException as exc:
        return (
            f"FinnHub insider transactions unavailable for {ticker}: "
            f"{_request_failure(exc)}"
        )
    except Exception as e:
        return f"FinnHub insider transactions unavailable for {ticker}: {e}"

    if not data or not data.get("data"):
        return f"No insider transaction data found for {ticker}"

    transactions = data["data"]
    lines = [f"## {ticker} Insider Transactions (FinnHub):\n"]
    lines.append("| Name | Share | Change | Transaction Date | Transaction Code |")
    lines.append("|---|---|---|---|---|")
    for t in transactions[:20]:
        lines.append(
            f"| {t.get('name', '')} | {t.get('share', '')} | {t.get('change', '')} "
            f"| {t.get('transactionDate', '')} | {t.get('transactionCode', '')} |"
        )

    return "\n".join(lines)
