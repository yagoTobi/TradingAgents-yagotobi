"""Tests for GET /api/portfolio/history + fetch_price_history (feat-portfolio-history-backend).

Covers the daily close-price series powering the frontend sparkline: date
filtering/mapping, the web-safe [] contract (unresolvable ticker, worker error),
the 365-day default window, and the 15-min TTL cache.

No live yfinance. ``fetch_price_history`` does a lazy
``from tradingagents.dataflows.stockstats_utils import load_ohlcv`` at call time,
so patching ``stockstats_utils.load_ohlcv`` (the source module attribute) is what
the lazy import resolves. Endpoint tests inject a fresh ``ThreadPoolExecutor`` per
test via the ``client`` fixture (same pattern as test_portfolio_skeleton) and
patch the router's ``fetch_price_history`` name directly.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from tradingagents.dataflows import stockstats_utils
from web.backend import portfolio as portfolio_mod
from web.backend.main import app


@pytest.fixture(autouse=True)
def _clear_history_cache():
    portfolio_mod._HISTORY_CACHE.clear()
    yield
    portfolio_mod._HISTORY_CACHE.clear()


@pytest.fixture()
def client():
    executor = ThreadPoolExecutor(max_workers=2)
    app.state.portfolio_executor = executor
    try:
        yield TestClient(app)
    finally:
        executor.shutdown(wait=False)


def test_fetch_history_maps_and_filters(monkeypatch):
    df = pd.DataFrame(
        {
            "Date": pd.to_datetime(
                ["2025-11-16", "2025-11-17", "2025-11-18", "2025-11-19"]
            ),
            "Close": [100.0, 101.0, 102.5, 103.75],
        }
    )
    monkeypatch.setattr(stockstats_utils, "load_ohlcv", lambda symbol, curr_date: df)

    points = portfolio_mod.fetch_price_history("AAPL", "2025-11-18")

    assert [p["date"] for p in points] == ["2025-11-18", "2025-11-19"]
    assert points[0]["close"] == 102.5
    assert points[1]["close"] == 103.75
    assert all(isinstance(p["close"], float) for p in points)
    dates = [p["date"] for p in points]
    assert dates == sorted(dates)


def test_fetch_history_unresolvable_returns_empty(monkeypatch):
    def _raise(symbol, curr_date):
        raise Exception("unresolvable symbol")

    monkeypatch.setattr(stockstats_utils, "load_ohlcv", _raise)

    points = portfolio_mod.fetch_price_history("XM29", "2025-11-18")

    assert points == []


def test_fetch_history_default_from(monkeypatch):
    today = pd.Timestamp.today().normalize()
    df = pd.DataFrame(
        {
            "Date": [
                today - pd.Timedelta(days=2),
                today - pd.Timedelta(days=1),
                today,
            ],
            "Close": [10.0, 11.0, 12.0],
        }
    )
    monkeypatch.setattr(stockstats_utils, "load_ohlcv", lambda symbol, curr_date: df)

    points = portfolio_mod.fetch_price_history("AAPL")

    assert isinstance(points, list)
    assert len(points) == 3


def test_history_endpoint_200(client, monkeypatch):
    monkeypatch.setattr(
        "web.backend.router_portfolio.fetch_price_history",
        lambda ticker, from_, isin=None: [{"date": "2025-11-18", "close": 540.2}],
    )

    resp = client.get("/api/portfolio/history?ticker=AAPL&from=2025-11-18")

    assert resp.status_code == 200
    body = resp.json()
    assert body["ticker"] == "AAPL"
    assert body["from"] == "2025-11-18"
    assert isinstance(body["points"], list)
    assert body["points"] == [{"date": "2025-11-18", "close": 540.2}]


def test_history_endpoint_never_500_on_error(client, monkeypatch):
    def _raise(ticker, from_, isin=None):
        raise RuntimeError("worker boom")

    monkeypatch.setattr("web.backend.router_portfolio.fetch_price_history", _raise)

    resp = client.get("/api/portfolio/history?ticker=AAPL&from=2025-11-18")

    assert resp.status_code == 200
    assert resp.json()["points"] == []


def test_history_cache_no_refetch(monkeypatch):
    calls: list[str] = []
    df = pd.DataFrame(
        {
            "Date": pd.to_datetime(["2025-11-18", "2025-11-19"]),
            "Close": [102.5, 103.75],
        }
    )

    def counting_load(symbol, curr_date):
        calls.append(symbol)
        return df

    monkeypatch.setattr(stockstats_utils, "load_ohlcv", counting_load)

    first = portfolio_mod.fetch_price_history("AAPL", "2025-11-18")
    second = portfolio_mod.fetch_price_history("AAPL", "2025-11-18")

    assert calls.count("AAPL") == 1
    assert first == second
