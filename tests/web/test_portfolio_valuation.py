"""Valuation tests for build_portfolio_payload (cockpit-m2 T2).

No real DB and no live yfinance: each test installs a fake ``CycleContext`` (via
``_install_ctx``) whose ``prices`` is a ``PriceCache`` built with ``__new__`` so
its ``_cache`` is seeded directly on the ``(symbol.upper(), as_of_date)`` key
that ``PriceCache.get`` reads. ``build_cycle_context`` is monkeypatched on the
``web.backend.portfolio`` module where the payload builder looks it up.
"""

from __future__ import annotations

import pytest

from tradingagents.cycle.context import CycleContext, PortfolioContext
from tradingagents.cycle.prices import PriceCache
from web.backend import portfolio as portfolio_mod

AS_OF = "2026-01-01"


@pytest.fixture(autouse=True)
def _clear_price_cache():
    portfolio_mod._PRICE_CACHE.clear()
    yield
    portfolio_mod._PRICE_CACHE.clear()

MIXED_POSITIONS = [
    {
        "symbol": "AAPL",
        "asset_class": "STK",
        "currency": "USD",
        "listing_exchange": "NASDAQ",
        "quantity": 10.0,
        "avg_cost_base": 100.0,
        "total_cost_basis_base": 1000.0,
        "realized_pnl_ytd_base": 0.0,
    },
    {
        "symbol": "VWCE",
        "asset_class": "ETF",
        "currency": "EUR",
        "listing_exchange": "XETRA",
        "quantity": 5.0,
        "avg_cost_base": 100.0,
        "total_cost_basis_base": 500.0,
        "realized_pnl_ytd_base": 10.0,
    },
    {
        "symbol": "ACWF",
        "asset_class": "FUND",
        "currency": "EUR",
        "listing_exchange": "AEB",
        "quantity": 20.0,
        "avg_cost_base": 20.0,
        "total_cost_basis_base": 400.0,
        "realized_pnl_ytd_base": 5.0,
    },
]

MIXED_PRICES = {"AAPL": 200.0, "VWCE.DE": 100.0}


def _fake_prices(price_map: dict[str, float]) -> PriceCache:
    cache = PriceCache.__new__(PriceCache)
    cache.as_of_date = AS_OF
    cache._cache = {(sym.upper(), AS_OF): px for sym, px in price_map.items()}
    cache._missing = []
    return cache


def _install_ctx(monkeypatch, *, positions, price_map, reconciled=True) -> CycleContext:
    portfolio_ctx = PortfolioContext(
        as_of_date=AS_OF, account_id="U123", positions=positions
    )
    ctx = CycleContext(
        portfolio=portfolio_ctx,
        prices=_fake_prices(price_map),
        memory=None,
        reconciled=reconciled,
    )
    monkeypatch.setattr(portfolio_mod, "build_cycle_context", lambda **kwargs: ctx)
    return ctx


def test_mixed_fixture_weights_sum_100(monkeypatch):
    _install_ctx(monkeypatch, positions=MIXED_POSITIONS, price_map=MIXED_PRICES)
    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    assert payload["nav_eur"] == 2900.0
    by_sym = {p["symbol"]: p for p in payload["positions"]}
    assert by_sym["AAPL"]["value"] == 2000.0
    assert by_sym["AAPL"]["value_basis"] == "market"
    assert by_sym["VWCE"]["value"] == 500.0
    assert by_sym["VWCE"]["value_basis"] == "market"

    total_weight = sum(p["weight_pct"] for p in payload["positions"])
    assert abs(total_weight - 100.0) <= 0.1


def test_mixed_fixture_nav_basis_mixed(monkeypatch):
    _install_ctx(monkeypatch, positions=MIXED_POSITIONS, price_map=MIXED_PRICES)
    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    assert payload["nav_basis"] == "mixed"


def test_unreconciled_returns_positions_and_false(monkeypatch):
    _install_ctx(
        monkeypatch,
        positions=MIXED_POSITIONS,
        price_map=MIXED_PRICES,
        reconciled=False,
    )
    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    assert payload["reconciled"] is False
    assert len(payload["positions"]) == 3


def test_nav_eur_zero_guard(monkeypatch):
    zero_positions = [
        {
            "symbol": "ZERO",
            "asset_class": "FUND",
            "currency": "EUR",
            "listing_exchange": "AEB",
            "quantity": 0.0,
            "avg_cost_base": 0.0,
            "total_cost_basis_base": 0.0,
            "realized_pnl_ytd_base": 0.0,
        }
    ]
    _install_ctx(monkeypatch, positions=zero_positions, price_map={})
    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    assert payload["nav_eur"] == 0.0
    assert all(p["weight_pct"] == 0.0 for p in payload["positions"])
    assert all(a["weight_pct"] == 0.0 for a in payload["allocation_by_asset_class"])


def test_fund_uses_cost_basis(monkeypatch):
    _install_ctx(monkeypatch, positions=MIXED_POSITIONS, price_map=MIXED_PRICES)
    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    fund = next(p for p in payload["positions"] if p["symbol"] == "ACWF")
    assert fund["value_basis"] == "cost"
    assert fund["value"] == 400.0
