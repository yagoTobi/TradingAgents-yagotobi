"""Web-suite guards for the portfolio enrichment path.

``build_portfolio_payload`` now fetches yfinance ``.info`` for sectors on the
default price budget, so every test that builds a payload would otherwise make a
live network call. Stub ``_fetch_sector`` to ``None`` by default and reset the
process-wide price/sector caches around each test so state never leaks. Tests
that exercise sector behavior re-monkeypatch ``_fetch_sector`` explicitly.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tradingagents.cycle.context import CycleContext, PortfolioContext
from tradingagents.cycle.prices import PriceCache
from web.backend import portfolio as portfolio_mod
from web.backend.main import app


@pytest.fixture(autouse=True)
def _no_live_yfinance_and_clean_caches(monkeypatch):
    portfolio_mod._PRICE_CACHE.clear()
    portfolio_mod._SECTOR_CACHE.clear()
    monkeypatch.setattr(portfolio_mod, "_fetch_sector", lambda ticker: None)
    monkeypatch.setattr(
        portfolio_mod,
        "_broker_position_values",
        lambda *_args, **_kwargs: {},
    )
    monkeypatch.setattr(
        portfolio_mod,
        "_broker_equity_summary",
        lambda *_args, **_kwargs: None,
    )
    yield
    portfolio_mod._PRICE_CACHE.clear()
    portfolio_mod._SECTOR_CACHE.clear()


@pytest.fixture
def client():
    """TestClient with fresh portfolio and digest executors for each test."""
    portfolio_executor = ThreadPoolExecutor(max_workers=2)
    digest_executor = ThreadPoolExecutor(max_workers=2)
    app.state.portfolio_executor = portfolio_executor
    app.state.digest_executor = digest_executor
    try:
        yield TestClient(app)
    finally:
        portfolio_executor.shutdown(wait=False)
        digest_executor.shutdown(wait=False)


@pytest.fixture
def install_cycle_context(monkeypatch):
    """Build and install a deterministic portfolio ``CycleContext``."""

    def _install(
        *,
        positions: list[dict[str, Any]],
        as_of_date: str,
        account_id: str = "U123",
        price_map: dict[str, float] | None = None,
        prices: Any | None = None,
        reconciled: bool = True,
        **portfolio_fields: Any,
    ) -> CycleContext:
        if prices is None:
            prices = PriceCache.__new__(PriceCache)
            prices.as_of_date = as_of_date
            prices._cache = {
                (symbol.upper(), as_of_date): price
                for symbol, price in (price_map or {}).items()
            }
            prices._missing = []
        context = CycleContext(
            portfolio=PortfolioContext(
                as_of_date=as_of_date,
                account_id=account_id,
                positions=positions,
                **portfolio_fields,
            ),
            prices=prices,
            reconciled=reconciled,
        )
        monkeypatch.setattr(
            portfolio_mod,
            "build_cycle_context",
            lambda **_kwargs: context,
        )
        return context

    return _install
