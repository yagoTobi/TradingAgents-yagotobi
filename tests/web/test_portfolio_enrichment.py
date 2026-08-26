"""Enrichment tests for build_portfolio_payload (feat-portfolio-enrichment-backend).

Covers the four new data points added to the /api/portfolio payload: instrument
``name`` (from the ``instruments`` table), ``sector`` (yfinance, cached +
budgeted), per-instrument ``lots`` + ``first_bought``, and ``unrealized_pnl_base``,
plus the top-level ``allocation_by_sector`` aggregate.

No real DB and no live yfinance: ``build_cycle_context`` is monkeypatched to a
fake ``CycleContext`` (mirroring test_portfolio_valuation / test_portfolio_pricing),
sectors come from a monkeypatched ``_fetch_sector``, and instrument names from a
monkeypatched ``_instrument_names``. The suite-wide ``tests/web/conftest.py``
fixture already stubs ``_fetch_sector`` to None and clears both caches; the
autouse fixture here re-clears both caches for defence in depth.
"""

from __future__ import annotations

import pytest

from tradingagents.cycle.context import CycleContext, PortfolioContext
from tradingagents.cycle.prices import PriceCache
from web.backend import portfolio as portfolio_mod

AS_OF = "2026-01-01"


@pytest.fixture(autouse=True)
def _clear_caches():
    portfolio_mod._PRICE_CACHE.clear()
    portfolio_mod._SECTOR_CACHE.clear()
    yield
    portfolio_mod._PRICE_CACHE.clear()
    portfolio_mod._SECTOR_CACHE.clear()


def _fake_prices(price_map: dict[str, float]) -> PriceCache:
    cache = PriceCache.__new__(PriceCache)
    cache.as_of_date = AS_OF
    cache._cache = {(sym.upper(), AS_OF): px for sym, px in price_map.items()}
    cache._missing = []
    return cache


def _install_ctx(
    monkeypatch,
    *,
    positions,
    price_map,
    reconciled=True,
    base_currency=None,
) -> CycleContext:
    ctx = CycleContext(
        portfolio=PortfolioContext(
            as_of_date=AS_OF,
            account_id="U123",
            positions=positions,
            cash_base_currency=base_currency,
        ),
        prices=_fake_prices(price_map),
        reconciled=reconciled,
    )
    monkeypatch.setattr(portfolio_mod, "build_cycle_context", lambda **kwargs: ctx)
    return ctx


def _pos(symbol, asset_class="STK", exchange="NASDAQ", currency="USD", **overrides):
    base = {
        "symbol": symbol,
        "asset_class": asset_class,
        "currency": currency,
        "listing_exchange": exchange,
        "quantity": 10.0,
        "avg_cost_base": 100.0,
        "total_cost_basis_base": 1000.0,
        "realized_pnl_ytd_base": 0.0,
    }
    base.update(overrides)
    return base


def test_name_from_instruments(monkeypatch):
    monkeypatch.setattr(
        portfolio_mod, "_instrument_names", lambda con_ids: {101: "MICROSOFT CORP"}
    )
    positions = [
        _pos("MSFT", con_id=101, lots_json="[]"),
        _pos("NODESC", con_id=999, lots_json="[]"),
    ]
    _install_ctx(monkeypatch, positions=positions, price_map={"MSFT": 110.0, "NODESC": 60.0})

    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    by_sym = {p["symbol"]: p for p in payload["positions"]}
    assert by_sym["MSFT"]["name"] == "MICROSOFT CORP"
    assert by_sym["NODESC"]["name"] == "NODESC"


def test_lots_and_first_bought(monkeypatch):
    lots_json = (
        '[{"qty_remaining":10,"price_native":100,"trade_dt":"2025-11-18 10:37:46"},'
        '{"qty_remaining":5,"price_native":90,"trade_dt":"2025-11-20 12:36:03"}]'
    )
    positions = [_pos("AAPL", currency="USD", lots_json=lots_json)]
    _install_ctx(monkeypatch, positions=positions, price_map={"AAPL": 200.0})

    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    pos = payload["positions"][0]
    assert len(pos["lots"]) == 2
    assert all(" " not in lot["trade_dt"] for lot in pos["lots"])
    by_dt = {lot["trade_dt"]: lot for lot in pos["lots"]}
    assert set(by_dt) == {"2025-11-18", "2025-11-20"}
    assert by_dt["2025-11-18"]["quantity"] == 10
    assert by_dt["2025-11-18"]["price_native"] == 100
    assert by_dt["2025-11-18"]["currency"] == "USD"
    assert pos["first_bought"] == "2025-11-18"


def test_unrealized_pnl_market_vs_cost(monkeypatch):
    positions = [
        _pos("AAPL", quantity=10.0, total_cost_basis_base=1500.0),
        _pos("ACWF", asset_class="FUND", exchange="AEB", currency="EUR",
             quantity=20.0, total_cost_basis_base=400.0),
    ]
    _install_ctx(monkeypatch, positions=positions, price_map={"AAPL": 200.0})

    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    by_sym = {p["symbol"]: p for p in payload["positions"]}
    assert by_sym["AAPL"]["value_basis"] == "market"
    assert by_sym["AAPL"]["unrealized_pnl_base"] == 500.0
    assert by_sym["ACWF"]["value_basis"] == "cost"
    assert by_sym["ACWF"]["unrealized_pnl_base"] is None


def test_broker_open_position_fills_pnl_and_converts_to_base(monkeypatch):
    positions = [
        _pos(
            "AVGS",
            con_id=101,
            currency="USD",
            quantity=10.0,
            total_cost_basis_base=900.0,
        ),
        _pos(
            "ACWF",
            con_id=202,
            asset_class="FUND",
            exchange="AEB",
            currency="EUR",
            quantity=20.0,
            total_cost_basis_base=400.0,
        ),
    ]
    _install_ctx(monkeypatch, positions=positions, price_map={"AVGS": 999.0})
    monkeypatch.setattr(
        portfolio_mod,
        "_broker_position_values",
        lambda *_args, **_kwargs: {
            101: {
                "quantity": 10.0,
                "market_value_native": 1200.0,
                "unrealized_pnl_native": 200.0,
                "fx_rate_to_base": 0.9,
            },
            202: {
                "quantity": 20.0,
                "market_value_native": 500.0,
                "unrealized_pnl_native": 100.0,
                "fx_rate_to_base": 1.0,
            },
        },
    )

    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    by_sym = {p["symbol"]: p for p in payload["positions"]}
    assert by_sym["AVGS"]["value"] == 1080.0
    assert by_sym["AVGS"]["unrealized_pnl_base"] == 180.0
    assert by_sym["ACWF"]["value_basis"] == "market"
    assert by_sym["ACWF"]["value"] == 500.0
    assert by_sym["ACWF"]["unrealized_pnl_base"] == 100.0


def test_broker_snapshot_defines_holdings_membership_quantity_and_value(monkeypatch):
    positions = [
        _pos(
            "GHOST",
            con_id=101,
            quantity=10.0,
            total_cost_basis_base=1500.0,
        ),
        _pos(
            "IEVL",
            con_id=202,
            currency="EUR",
            quantity=12.0,
            total_cost_basis_base=120.0,
        ),
    ]
    _install_ctx(
        monkeypatch,
        positions=positions,
        price_map={"GHOST": 200.0, "IEVL": 99.0},
        base_currency="EUR",
    )
    monkeypatch.setattr(
        portfolio_mod,
        "_instrument_names",
        lambda con_ids: {
            202: "ISHARES EDGE MSCI EUROPE VALUE",
            303: "TAKE-TWO INTERACTIVE SOFTWARE",
        },
    )
    monkeypatch.setattr(
        portfolio_mod,
        "_broker_position_values",
        lambda *_args, **_kwargs: {
            202: {
                "report_date": AS_OF,
                "con_id": 202,
                "symbol": "IEVL",
                "asset_class": "ETF",
                "currency": "EUR",
                "quantity": 10.0,
                "cost_price": 10.0,
                "cost_basis_native": 100.0,
                "close_price": 11.0,
                "market_value_native": 110.0,
                "unrealized_pnl_native": 10.0,
                "fx_rate_to_base": 1.0,
            },
            303: {
                "report_date": AS_OF,
                "con_id": 303,
                "symbol": "TKE",
                "asset_class": "STK",
                "currency": "EUR",
                "quantity": 4.0,
                "cost_price": 20.0,
                "cost_basis_native": 80.0,
                "close_price": 25.0,
                "market_value_native": 100.0,
                "unrealized_pnl_native": 20.0,
                "fx_rate_to_base": 1.0,
            },
        },
    )

    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    by_symbol = {position["symbol"]: position for position in payload["positions"]}
    assert set(by_symbol) == {"IEVL", "TKE"}
    assert by_symbol["IEVL"]["quantity"] == 10.0
    assert by_symbol["IEVL"]["value"] == 110.0
    assert by_symbol["TKE"]["quantity"] == 4.0
    assert by_symbol["TKE"]["value"] == 100.0
    assert payload["nav_eur"] == 210.0


def test_broker_equity_summary_defines_exact_nav_and_report_date(monkeypatch):
    positions = [
        _pos(
            "IEVL",
            con_id=202,
            currency="EUR",
            quantity=10.0,
            total_cost_basis_base=100.0,
        ),
    ]
    _install_ctx(
        monkeypatch,
        positions=positions,
        price_map={},
        base_currency="EUR",
    )
    monkeypatch.setattr(
        portfolio_mod,
        "_broker_position_values",
        lambda *_args, **_kwargs: {
            202: {
                "report_date": "2025-12-31",
                "con_id": 202,
                "symbol": "IEVL",
                "asset_class": "ETF",
                "currency": "EUR",
                "quantity": 10.0,
                "cost_price": 10.0,
                "cost_basis_native": 100.0,
                "close_price": 11.0,
                "market_value_native": 110.0,
                "unrealized_pnl_native": 10.0,
                "fx_rate_to_base": 1.0,
            },
        },
    )
    monkeypatch.setattr(
        portfolio_mod,
        "_broker_equity_summary",
        lambda *_args, **_kwargs: {
            "report_date": "2025-12-31",
            "currency": "EUR",
            "cash": 790.0,
            "stock": 110.0,
            "funds": 0.0,
            "dividend_accruals": 5.0,
            "interest_accruals": 2.0,
            "total": 907.0,
        },
    )

    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    assert payload["as_of_date"] == "2025-12-31"
    assert payload["nav_eur"] == 907.0
    assert payload["nav_degraded"] is False
    assert payload["holdings_basis"] == "broker"
    assert payload["positions"][0]["value"] == 110.0


def test_changed_quantity_uses_broker_quantity_mark_and_cost_basis(monkeypatch):
    positions = [
        _pos(
            "IEVL",
            con_id=101,
            currency="EUR",
            quantity=12.0,
            total_cost_basis_base=120.0,
        )
    ]
    _install_ctx(monkeypatch, positions=positions, price_map={})
    monkeypatch.setattr(
        portfolio_mod,
        "_broker_position_values",
        lambda *_args, **_kwargs: {
            101: {
                "symbol": "IEVL",
                "asset_class": "ETF",
                "currency": "EUR",
                "quantity": 10.0,
                "cost_price": 10.0,
                "cost_basis_native": 100.0,
                "close_price": 11.0,
                "market_value_native": 110.0,
                "unrealized_pnl_native": 10.0,
                "fx_rate_to_base": 1.0,
            }
        },
    )

    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    position = payload["positions"][0]
    assert position["quantity"] == 10.0
    assert position["avg_cost_base"] == 10.0
    assert position["value"] == 110.0
    assert position["unrealized_pnl_base"] == 10.0


def test_ledger_fallback_uses_external_price_when_broker_snapshot_is_unavailable(
    monkeypatch,
):
    positions = [
        _pos(
            "CSPX",
            con_id=101,
            currency="USD",
            quantity=10.0,
            total_cost_basis_base=900.0,
        )
    ]
    _install_ctx(
        monkeypatch,
        positions=positions,
        price_map={"CSPX": 120.0},
        base_currency="EUR",
    )
    monkeypatch.setattr(
        portfolio_mod,
        "_broker_position_values",
        lambda *_args, **_kwargs: {},
    )

    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    position = payload["positions"][0]
    assert position["value"] == 1200.0
    assert position["unrealized_pnl_base"] == 300.0


def test_sector_from_yf_and_allocation(monkeypatch):
    def fake_fetch(ticker):
        return "Technology" if ticker.upper() == "AAPL" else None

    monkeypatch.setattr(portfolio_mod, "_fetch_sector", fake_fetch)
    positions = [
        _pos("AAPL", quantity=10.0, total_cost_basis_base=1000.0),
        _pos("VWCE", asset_class="ETF", exchange="XETRA", currency="EUR",
             quantity=5.0, total_cost_basis_base=500.0),
    ]
    _install_ctx(
        monkeypatch, positions=positions, price_map={"AAPL": 200.0, "VWCE.DE": 100.0}
    )

    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    by_sym = {p["symbol"]: p for p in payload["positions"]}
    assert by_sym["AAPL"]["sector"] == "Technology"
    assert by_sym["VWCE"]["sector"] == "Other"

    alloc = payload["allocation_by_sector"]
    assert [a["sector"] for a in alloc] == ["Technology", "Other"]
    assert alloc[0]["value"] == 2000.0
    assert alloc[0]["weight_pct"] == 80.0
    assert alloc[1]["value"] == 500.0
    assert alloc[1]["weight_pct"] == 20.0
    assert "allocation_by_asset_class" in payload


def test_sector_negative_cache_no_refetch(monkeypatch):
    calls: list[str] = []

    def counting_fetch(ticker):
        calls.append(ticker)
        return None

    monkeypatch.setattr(portfolio_mod, "_fetch_sector", counting_fetch)
    positions = [_pos("AAPL", quantity=10.0, total_cost_basis_base=1000.0)]
    _install_ctx(monkeypatch, positions=positions, price_map={"AAPL": 200.0})

    portfolio_mod.build_portfolio_payload("U123", AS_OF)
    portfolio_mod.build_portfolio_payload("U123", AS_OF)

    assert calls.count("AAPL") == 1


def test_malformed_lots_json_safe(monkeypatch):
    positions = [_pos("AAPL", lots_json="not json")]
    _install_ctx(monkeypatch, positions=positions, price_map={"AAPL": 200.0})

    payload = portfolio_mod.build_portfolio_payload("U123", AS_OF)

    pos = payload["positions"][0]
    assert pos["lots"] == []
    assert pos["first_bought"] is None
