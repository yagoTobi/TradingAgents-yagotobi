"""Subcategory payload tests for build_portfolio_payload (cockpit-portfolio-sectors T3).

Extends the fake-CycleContext pattern from test_portfolio_valuation.py: prices
come from a __new__-built PriceCache and build_cycle_context is monkeypatched on
the web.backend.portfolio module. The payload builder is additionally backed by a
real temp sqlite ledger DB (schema + seed subcategories + instruments rows) so
seed_auto_subcategories / list_subcategories / get_instrument_subcategories run
against real data via a patched ledger_store.open_db.

No live yfinance: every position is asset_class "FUND", which PriceCache.get
resolves to None without a fetch, so values fall to cost basis.
"""

from __future__ import annotations

import pytest

from tradingagents.cycle.context import CycleContext, PortfolioContext
from tradingagents.cycle.prices import PriceCache
from tradingagents.storage import ledger_store
from web.backend import portfolio as portfolio_mod

AS_OF = "2026-01-01"
ACCOUNT = "U123"


@pytest.fixture(autouse=True)
def _clear_caches():
    portfolio_mod._PRICE_CACHE.clear()
    portfolio_mod._SECTOR_CACHE.clear()
    yield
    portfolio_mod._PRICE_CACHE.clear()
    portfolio_mod._SECTOR_CACHE.clear()


def _fake_prices() -> PriceCache:
    cache = PriceCache.__new__(PriceCache)
    cache.as_of_date = AS_OF
    cache._cache = {}
    cache._missing = []
    return cache


def _install_ctx(monkeypatch, positions, *, reconciled=True) -> CycleContext:
    portfolio_ctx = PortfolioContext(
        as_of_date=AS_OF, account_id=ACCOUNT, positions=positions
    )
    ctx = CycleContext(
        portfolio=portfolio_ctx,
        prices=_fake_prices(),
        reconciled=reconciled,
    )
    monkeypatch.setattr(portfolio_mod, "build_cycle_context", lambda **kwargs: ctx)
    return ctx


def _setup_db(monkeypatch, tmp_path, instruments):
    """Create a temp ledger DB, insert instrument rows, and patch open_db onto it.

    ``instruments`` is a list of ``(con_id, symbol, asset_class, description, isin)``.
    open_db()'s schema init seeds the 10 subcategory buckets; build_portfolio_payload
    later runs seed_auto_subcategories against these instrument rows.
    """
    db_path = tmp_path / "ledger.db"
    orig_open_db = ledger_store.open_db
    with orig_open_db(db_path) as conn:
        conn.executemany(
            "INSERT INTO instruments"
            "(con_id, symbol, asset_class, description, isin, last_seen_at) "
            "VALUES (?, ?, ?, ?, ?, 0)",
            instruments,
        )
    monkeypatch.setattr(ledger_store, "open_db", lambda path=None: orig_open_db(db_path))
    return db_path


def _pos(con_id, symbol, cost, *, asset_class="FUND", currency="EUR", exch="AEB"):
    return {
        "con_id": con_id,
        "symbol": symbol,
        "asset_class": asset_class,
        "currency": currency,
        "listing_exchange": exch,
        "quantity": 1.0,
        "avg_cost_base": cost,
        "total_cost_basis_base": cost,
        "realized_pnl_ytd_base": 0.0,
    }


GOLD = (101, "SGLD", "FUND", "INVESCO PHYSICAL GOLD", "IE00B579F325")
WORLD = (102, "IWDA", "FUND", "ISHARES CORE MSCI WORLD", "IE00B4L5Y983")
EUROPE = (103, "MEUD", "FUND", "ISHARES STOXX EUROPE 600", "IE00B3RBWM25")


def test_subcategory_in_every_position(monkeypatch, tmp_path):
    _setup_db(monkeypatch, tmp_path, [GOLD, WORLD])
    _install_ctx(monkeypatch, [_pos(101, "SGLD", 1000.0), _pos(102, "IWDA", 2000.0)])

    payload = portfolio_mod.build_portfolio_payload(ACCOUNT, AS_OF)

    assert len(payload["positions"]) == 2
    for pos in payload["positions"]:
        assert isinstance(pos["instrument_key"], str) and pos["instrument_key"]
        sub = pos["subcategory"]
        assert set(sub) >= {"id", "label", "color_hex"}
        assert isinstance(sub["id"], int)
        assert isinstance(sub["label"], str) and sub["label"]
        assert isinstance(sub["color_hex"], str) and sub["color_hex"].startswith("#")


def test_allocation_by_subcategory_present_and_ordered(monkeypatch, tmp_path):
    _setup_db(monkeypatch, tmp_path, [WORLD, GOLD])
    _install_ctx(monkeypatch, [_pos(102, "IWDA", 3000.0), _pos(101, "SGLD", 1000.0)])

    payload = portfolio_mod.build_portfolio_payload(ACCOUNT, AS_OF)
    alloc = payload["allocation_by_subcategory"]

    gold = next(e for e in alloc if e["label"] == "Gold")
    assert gold["weight_pct"] > 0

    # Global Core Equity (sort_order 1) must precede Gold (sort_order 6).
    ids = [e["id"] for e in alloc]
    assert ids == [1, 6]


def test_allocation_by_subcategory_weights_sum_100(monkeypatch, tmp_path):
    _setup_db(monkeypatch, tmp_path, [GOLD, WORLD, EUROPE])
    _install_ctx(
        monkeypatch,
        [
            _pos(101, "SGLD", 1000.0),
            _pos(102, "IWDA", 2000.0),
            _pos(103, "MEUD", 3000.0),
        ],
    )

    payload = portfolio_mod.build_portfolio_payload(ACCOUNT, AS_OF)

    total = sum(e["weight_pct"] for e in payload["allocation_by_subcategory"])
    assert abs(total - 100.0) <= 0.1


def test_unassigned_fallback_for_unmapped_isin(monkeypatch, tmp_path):
    _setup_db(monkeypatch, tmp_path, [])
    _install_ctx(monkeypatch, [_pos(999, "NOPE", 500.0)])

    payload = portfolio_mod.build_portfolio_payload(ACCOUNT, AS_OF)

    pos = payload["positions"][0]
    assert pos["subcategory"]["label"] == "Unassigned"


def test_snapshot_only_remx_uses_deterministic_satellite_fallback(monkeypatch, tmp_path):
    _setup_db(monkeypatch, tmp_path, [])
    _install_ctx(monkeypatch, [_pos(998, "REMX", 500.0)])

    payload = portfolio_mod.build_portfolio_payload(ACCOUNT, AS_OF)

    pos = payload["positions"][0]
    assert pos["instrument_key"] == "SYM:REMX"
    assert pos["subcategory"]["label"] == "Satellites"


def test_sector_still_present(monkeypatch, tmp_path):
    _setup_db(monkeypatch, tmp_path, [GOLD, WORLD])
    _install_ctx(monkeypatch, [_pos(101, "SGLD", 1000.0), _pos(102, "IWDA", 2000.0)])

    payload = portfolio_mod.build_portfolio_payload(ACCOUNT, AS_OF)

    assert all("sector" in p for p in payload["positions"])
    assert "allocation_by_sector" in payload
    assert isinstance(payload["allocation_by_sector"], list)
    assert "allocation_by_asset_class" in payload


def test_instrument_key_isin_used_when_present(monkeypatch, tmp_path):
    _setup_db(monkeypatch, tmp_path, [EUROPE])
    _install_ctx(monkeypatch, [_pos(103, "MEUD", 1000.0)])

    payload = portfolio_mod.build_portfolio_payload(ACCOUNT, AS_OF)

    assert payload["positions"][0]["instrument_key"] == "IE00B3RBWM25"


def test_instrument_key_sym_fallback_for_no_isin(monkeypatch, tmp_path):
    _setup_db(monkeypatch, tmp_path, [])
    _install_ctx(monkeypatch, [_pos(700, "CASHX", 500.0)])

    payload = portfolio_mod.build_portfolio_payload(ACCOUNT, AS_OF)

    assert payload["positions"][0]["instrument_key"] == "SYM:CASHX"
