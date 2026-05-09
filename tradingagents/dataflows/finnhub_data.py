import os
from datetime import datetime, timedelta


def _get_client():
    import finnhub
    api_key = os.getenv("FINNHUB_API_KEY")
    if not api_key:
        raise ValueError("FINNHUB_API_KEY environment variable is not set.")
    return finnhub.Client(api_key=api_key)


def get_news_finnhub(ticker: str, start_date: str, end_date: str) -> str:
    try:
        client = _get_client()
        news = client.company_news(ticker, _from=start_date, to=end_date)
    except ValueError:
        raise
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
        client = _get_client()
        news = client.general_news("general", min_id=0)
    except ValueError:
        raise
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
        client = _get_client()
        data = client.stock_insider_transactions(ticker)
    except ValueError:
        raise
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
