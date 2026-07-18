"""Pricing-path tests for build_portfolio_payload (fix-portfolio-503-pricing).

Proves the 503 fix: positions are priced by the yfinance-safe suffixed
``analyst_ticker`` (not the raw IBKR symbol), a process-wide TTL cache serves
positive and negative results across requests, and a wall-clock budget stops
live fetches so the endpoint returns under the router's 10s timeout.

No real DB and no live yfinance: ``build_cycle_context`` is monkeypatched and
``prices`` is a ``RecordingPrices`` fake that logs the ticker it was asked for.
"""

from __future__ import annotations

import threading
import time

import pytest

from tradingagents.cycle.context import CycleContext, PortfolioContext
from web.backend import portfolio as portfolio_mod

AS_OF = "2026-01-01"

EU_POSITION = {
    "symbol": "CSPX",
    "asset_class": "ETF",
    "currency": "USD",
    "listing_exchange": "LSE",
    "quantity": 10.0,
    "avg_cost_base": 400.0,
    "total_cost_basis_base": 4000.0,
    "realized_pnl_ytd_base": 0.0,
}

US_POSITION = {
    "symbol": "AAPL",
    "asset_class": "STK",
    "currency": "USD",
    "listing_exchange": "NASDAQ",
    "quantity": 10.0,
    "avg_cost_base": 100.0,
    "total_cost_basis_base": 1000.0,
    "realized_pnl_ytd_base": 0.0,
}


class RecordingPrices:
    def __init__(self, price_for=None, calls=None):
        self.price_for = price_for or {}
        self.calls = calls if calls is not None else []

    def get(self, ticker, asset_class):
        self.calls.append(ticker)
        return self.price_for.get(ticker)


@pytest.fixture(autouse=True)
def _clear_price_cache():
    portfolio_mod._PRICE_CACHE.clear()
    yield
    portfolio_mod._PRICE_CACHE.clear()


def _install_ctx(monkeypatch, positions, prices):
    portfolio_ctx = PortfolioContext(
        as_of_date=AS_OF, account_id="U123", positions=positions
    )
    ctx = CycleContext(
        portfolio=portfolio_ctx, prices=prices, memory=None, reconciled=True
    )
    monkeypatch.setattr(portfolio_mod, "build_cycle_context", lambda **kwargs: ctx)
    return ctx


def test_pricing_uses_analyst_ticker(monkeypatch):
    prices = RecordingPrices(price_for={"CSPX.L": 500.0})
    _install_ctx(monkeypatch, [EU_POSITION], prices)

    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    pos = payload["positions"][0]
    assert prices.calls == ["CSPX.L"]
    assert pos["value_basis"] == "market"
    assert pos["value"] == 5000.0


def test_over_budget_falls_back_to_cost(monkeypatch):
    monkeypatch.setattr(portfolio_mod, "_PRICE_BUDGET_S", 0.0)
    prices = RecordingPrices(price_for={"AAPL": 200.0})
    _install_ctx(monkeypatch, [US_POSITION], prices)

    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    pos = payload["positions"][0]
    assert prices.calls == []
    assert pos["value_basis"] == "cost"
    assert pos["value"] == 1000.0


def test_negative_cache_prevents_refetch(monkeypatch):
    shared_calls: list[str] = []

    def factory(**kwargs):
        prices = RecordingPrices(price_for={}, calls=shared_calls)
        portfolio_ctx = PortfolioContext(
            as_of_date=AS_OF, account_id="U123", positions=[EU_POSITION]
        )
        return CycleContext(
            portfolio=portfolio_ctx, prices=prices, memory=None, reconciled=True
        )

    monkeypatch.setattr(portfolio_mod, "build_cycle_context", factory)

    portfolio_mod.build_portfolio_payload("U123", AS_OF)
    portfolio_mod.build_portfolio_payload("U123", AS_OF)

    assert shared_calls.count("CSPX.L") == 1


def test_cache_hit_is_free_even_over_budget(monkeypatch):
    portfolio_mod._PRICE_CACHE[("AAPL", AS_OF)] = (200.0, time.monotonic() + 999)
    monkeypatch.setattr(portfolio_mod, "_PRICE_BUDGET_S", 0.0)
    prices = RecordingPrices(price_for={})
    _install_ctx(monkeypatch, [US_POSITION], prices)

    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    pos = payload["positions"][0]
    assert prices.calls == []
    assert pos["value_basis"] == "market"
    assert pos["value"] == 2000.0


class SleepyPrices:
    def __init__(self, sleep_s, price_for=None):
        self.sleep_s = sleep_s
        self.price_for = price_for or {}
        self.calls = []
        self._lock = threading.Lock()

    def get(self, ticker, asset_class):
        with self._lock:
            self.calls.append(ticker)
        time.sleep(self.sleep_s)
        return self.price_for.get(ticker)


def _make_positions(n, asset_class="STK", exchange="NASDAQ"):
    return [
        {
            "symbol": f"SYM{i}",
            "asset_class": asset_class,
            "currency": "USD",
            "listing_exchange": exchange,
            "quantity": 10.0,
            "avg_cost_base": 100.0,
            "total_cost_basis_base": 1000.0,
            "realized_pnl_ytd_base": 0.0,
        }
        for i in range(n)
    ]


def test_parallel_prices_all_in_one_call(monkeypatch):
    positions = _make_positions(6)
    prices = SleepyPrices(0.2, price_for={f"SYM{i}": 200.0 + i for i in range(6)})
    _install_ctx(monkeypatch, positions, prices)

    t0 = time.monotonic()
    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)
    elapsed = time.monotonic() - t0

    assert len(payload["positions"]) == 6
    assert all(p["value_basis"] == "market" for p in payload["positions"])
    assert elapsed < 0.8, f"6x0.2s serial=1.2s vs parallel~0.2s; got {elapsed:.2f}s"


def test_parallel_respects_budget(monkeypatch):
    monkeypatch.setattr(portfolio_mod, "_PRICE_BUDGET_S", 0.1)
    positions = _make_positions(6)
    prices = SleepyPrices(1.0, price_for={f"SYM{i}": 200.0 for i in range(6)})
    _install_ctx(monkeypatch, positions, prices)

    t0 = time.monotonic()
    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)
    elapsed = time.monotonic() - t0

    assert elapsed < 0.9, f"0.1s budget must not block on 1s fetches; got {elapsed:.2f}s"
    assert all(p["value_basis"] == "cost" for p in payload["positions"])


def test_parallel_negative_cache(monkeypatch):
    prices = RecordingPrices(price_for={})
    _install_ctx(monkeypatch, _make_positions(3), prices)

    portfolio_mod.build_portfolio_payload("U123", AS_OF)
    assert sorted(prices.calls) == ["SYM0", "SYM1", "SYM2"]

    portfolio_mod.build_portfolio_payload("U123", AS_OF)
    assert sorted(prices.calls) == ["SYM0", "SYM1", "SYM2"]


def test_parallel_thread_safety_smoke(monkeypatch):
    positions = _make_positions(30)
    prices = SleepyPrices(0.01, price_for={f"SYM{i}": 100.0 + i for i in range(30)})
    _install_ctx(monkeypatch, positions, prices)

    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    assert len(payload["positions"]) == 30
    assert all(p["value_basis"] == "market" for p in payload["positions"])
    assert len(portfolio_mod._PRICE_CACHE) == 30
