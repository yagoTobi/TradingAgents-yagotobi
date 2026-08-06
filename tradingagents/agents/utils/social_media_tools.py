from typing import Annotated

from langchain_core.tools import tool

from tradingagents.dataflows.interface import route_to_vendor


@tool
def get_reddit_sentiment(
    ticker: Annotated[str, "Ticker symbol of the company (e.g. AAPL)"],
    start_date: Annotated[str, "Start date in yyyy-mm-dd format"],
    end_date: Annotated[str, "End date in yyyy-mm-dd format"],
) -> str:
    """
    Retrieve Reddit posts and sentiment for a stock ticker from r/wallstreetbets,
    r/stocks, r/investing, and r/StockMarket. Returns top posts sorted by score
    with engagement metrics.
    """
    return route_to_vendor("get_reddit_sentiment", ticker, start_date, end_date)


@tool
def get_twitter_sentiment(
    ticker: Annotated[str, "Ticker symbol of the company (e.g. AAPL)"],
    start_date: Annotated[str, "Start date in yyyy-mm-dd format"],
    end_date: Annotated[str, "End date in yyyy-mm-dd format"],
) -> str:
    """
    Retrieve recent X/Twitter posts for a stock ticker cashtag (e.g. $AAPL).
    Requires TWITTER_BEARER_TOKEN. Only covers the last 7 days on the Basic API tier.
    """
    return route_to_vendor("get_twitter_sentiment", ticker, start_date, end_date)
