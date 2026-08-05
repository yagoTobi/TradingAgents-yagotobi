"""Cash wiring tests for build_portfolio_payload (cockpit T18).

Mirrors test_portfolio_valuation's fake-CycleContext pattern (no DB, no live
yfinance), but seeds the T17 cash fields on PortfolioContext to assert the
payload surfaces cash honestly:

  - cash object carries per-currency + base total + basis + degraded list
  - nav_eur INCLUDES cash, while position/allocation weights stay positions-only
  - nav_degraded mirrors the CashAggregation degraded flag
  - no cash flows -> cash is None and nav_eur is unchanged

The USD-degraded numbers ({EUR: 3169398.42, USD: 397022.77}, base 3239111.54,
degraded USD) are the real local-ledger result recorded in
.omo/evidence/task-17-cockpit-ux-repair.txt.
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
        "symbol": "AAPL", "asset_class": "STK", "currency": "USD",
        "listing_exchange": "NASDAQ", "quantity": 10.0, "avg_cost_base": 100.0,
        "total_cost_basis_base": 1000.0, "realized_pnl_ytd_base": 0.0,
    },
    {
        "symbol": "VWCE", "asset_class": "ETF", "currency": "EUR",
        "listing_exchange": "XETRA", "quantity": 5.0, "avg_cost_base": 100.0,
        "total_cost_basis_base": 500.0, "realized_pnl_ytd_base": 10.0,
    },
]
MIXED_PRICES = {"AAPL": 200.0, "VWCE.DE": 100.0}
POSITIONS_VALUE = 2500.0


def _fake_prices(price_map: dict[str, float]) -> PriceCache:
    cache = PriceCache.__new__(PriceCache)
    cache.as_of_date = AS_OF
    cache._cache = {(sym.upper(), AS_OF): px for sym, px in price_map.items()}
    cache._missing = []
    return cache


def _install_ctx(monkeypatch, *, positions, price_map, cash=None, reconciled=True):
    portfolio_ctx = PortfolioContext(
        as_of_date=AS_OF, account_id="U123", positions=positions, **(cash or {})
    )
    ctx = CycleContext(
        portfolio=portfolio_ctx,
        prices=_fake_prices(price_map),
        memory=None,
        reconciled=reconciled,
    )
    monkeypatch.setattr(portfolio_mod, "build_cycle_context", lambda **kwargs: ctx)
    return ctx


CONFIDENT_CASH = {
    "cash_by_ccy": {"EUR": 1000.0, "USD": 500.0},
    "cash_base_currency": "EUR",
    "cash_total_base": 1450.0,
    "cash_degraded": False,
    "cash_degraded_currencies": (),
}

DEGRADED_CASH = {
    "cash_by_ccy": {"EUR": 3169398.42, "USD": 397022.77},
    "cash_base_currency": "EUR",
    "cash_total_base": 3239111.54,
    "cash_degraded": True,
    "cash_degraded_currencies": ("USD",),
}


def test_payload_carries_cash_per_currency_base_and_basis(monkeypatch):
    _install_ctx(monkeypatch, positions=MIXED_POSITIONS, price_map=MIXED_PRICES,
                 cash=CONFIDENT_CASH)
    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    cash = payload["cash"]
    assert cash["by_currency"] == [
        {"currency": "EUR", "amount": 1000.0},
        {"currency": "USD", "amount": 500.0},
    ]
    assert cash["base_currency"] == "EUR"
    assert cash["total_base"] == 1450.0
    assert cash["basis"] == "confident"
    assert cash["degraded_currencies"] == []


def test_nav_includes_cash_but_weights_stay_positions_only(monkeypatch):
    _install_ctx(monkeypatch, positions=MIXED_POSITIONS, price_map=MIXED_PRICES,
                 cash=CONFIDENT_CASH)
    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    assert payload["nav_eur"] == POSITIONS_VALUE + 1450.0

    by_sym = {p["symbol"]: p for p in payload["positions"]}
    assert by_sym["AAPL"]["weight_pct"] == round(2000.0 / POSITIONS_VALUE * 100, 4)
    assert by_sym["VWCE"]["weight_pct"] == round(500.0 / POSITIONS_VALUE * 100, 4)
    assert abs(sum(p["weight_pct"] for p in payload["positions"]) - 100.0) <= 0.1
    assert abs(sum(a["weight_pct"] for a in payload["allocation_by_asset_class"]) - 100.0) <= 0.1


def test_nav_degraded_true_when_cash_degraded(monkeypatch):
    _install_ctx(monkeypatch, positions=MIXED_POSITIONS, price_map=MIXED_PRICES,
                 cash=DEGRADED_CASH)
    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    assert payload["nav_degraded"] is True
    assert payload["cash"]["basis"] == "degraded"
    assert payload["cash"]["degraded_currencies"] == ["USD"]
    assert payload["nav_eur"] == POSITIONS_VALUE + 3239111.54


def test_no_cash_flows_yields_null_cash_and_not_degraded(monkeypatch):
    _install_ctx(monkeypatch, positions=MIXED_POSITIONS, price_map=MIXED_PRICES)
    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    assert payload["cash"] is None
    assert payload["nav_degraded"] is False
    assert payload["nav_eur"] == POSITIONS_VALUE
