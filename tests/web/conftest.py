"""Web-suite guards for the portfolio enrichment path.

``build_portfolio_payload`` now fetches yfinance ``.info`` for sectors on the
default price budget, so every test that builds a payload would otherwise make a
live network call. Stub ``_fetch_sector`` to ``None`` by default and reset the
process-wide price/sector caches around each test so state never leaks. Tests
that exercise sector behavior re-monkeypatch ``_fetch_sector`` explicitly.
"""

from __future__ import annotations

import pytest

from web.backend import portfolio as portfolio_mod


@pytest.fixture(autouse=True)
def _no_live_yfinance_and_clean_caches(monkeypatch):
    portfolio_mod._PRICE_CACHE.clear()
    portfolio_mod._SECTOR_CACHE.clear()
    monkeypatch.setattr(portfolio_mod, "_fetch_sector", lambda ticker: None)
    yield
    portfolio_mod._PRICE_CACHE.clear()
    portfolio_mod._SECTOR_CACHE.clear()
