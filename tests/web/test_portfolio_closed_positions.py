"""Tests for GET /api/portfolio/closed-positions (T27).

Covers:
- endpoint payload shape
- cloud short-circuit (available: false, reason: local-only)
- empty payload when no account resolved
- timeout → 503
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from web.backend.main import app


@pytest.fixture()
def client():
    executor = ThreadPoolExecutor(max_workers=2)
    app.state.portfolio_executor = executor
    try:
        yield TestClient(app)
    finally:
        executor.shutdown(wait=False)


_SAMPLE_PAYLOAD = {
    "matching_rule": "FIFO",
    "view": "management",
    "closed_positions": [
        {
            "account_id": "U123",
            "con_id": 101,
            "symbol": "AAPL",
            "name": "Apple Inc.",
            "isin": "US0378331005",
            "listing_exchange": "NASDAQ",
            "asset_class": "STK",
            "currency": "USD",
            "base_currency": "EUR",
            "matching_rule": "FIFO",
            "view": "management",
            "episode_index": 1,
            "quantity": 2,
            "entry_date": "2024-01-02",
            "entry_avg_price_native": 150.0,
            "entry_avg_price_base": 138.0,
            "exit_date": "2024-06-01",
            "exit_avg_price_native": 180.0,
            "exit_avg_price_base": 165.6,
            "cost_basis_base": 276.0,
            "proceeds_base": 552.0,
            "fees_base": 0.0,
            "realized_pnl_base": 276.0,
            "holding_period_days": 151,
            "subcategory": {"id": 1, "label": "US Equities", "color_hex": "#4f8ef7"},
        }
    ],
    "unmatched_count": 3,
    "available": True,
    "reason": None,
}


@pytest.mark.unit
def test_closed_positions_payload_shape(client, monkeypatch):
    """Endpoint returns expected keys when the build succeeds."""
    monkeypatch.setattr(
        "web.backend.router_portfolio.build_closed_positions_payload",
        lambda _acc: _SAMPLE_PAYLOAD,
    )

    resp = client.get("/api/portfolio/closed-positions")

    assert resp.status_code == 200
    body = resp.json()
    assert body["matching_rule"] == "FIFO"
    assert body["view"] == "management"
    assert isinstance(body["closed_positions"], list)
    assert "unmatched_count" in body
    assert body["unmatched_count"] == 3
    assert body["closed_positions"][0]["symbol"] == "AAPL"


@pytest.mark.unit
def test_closed_positions_cloud_short_circuit(client, monkeypatch):
    """Cloud mode returns {available: false, reason: local-only} without touching the DB."""
    monkeypatch.setattr("web.backend.router_portfolio.is_cloud_mode", lambda: True)

    resp = client.get("/api/portfolio/closed-positions")

    assert resp.status_code == 200
    body = resp.json()
    assert body["available"] is False
    assert body["reason"] == "local-only"


@pytest.mark.unit
def test_closed_positions_no_account_returns_empty(client, monkeypatch):
    """No resolved account returns the empty payload (never 500)."""
    monkeypatch.setattr(
        "web.backend.router_portfolio.build_closed_positions_payload",
        lambda _acc: {"matching_rule": "FIFO", "view": "management", "closed_positions": [], "unmatched_count": 0},
    )

    resp = client.get("/api/portfolio/closed-positions")

    assert resp.status_code == 200
    body = resp.json()
    assert body["closed_positions"] == []
    assert body["unmatched_count"] == 0
    assert body["matching_rule"] == "FIFO"
    assert body["view"] == "management"


@pytest.mark.unit
def test_closed_positions_timeout_returns_503(client, monkeypatch):
    """A slow build within the executor times out with 503."""
    release = threading.Event()

    def _slow(_acc):
        release.wait(timeout=30)
        return {"matching_rule": "FIFO", "view": "management", "closed_positions": [], "unmatched_count": 0}

    monkeypatch.setattr("web.backend.router_portfolio.build_closed_positions_payload", _slow)
    monkeypatch.setattr("web.backend.router_portfolio.PORTFOLIO_FETCH_TIMEOUT_S", 0.1)

    try:
        resp = client.get("/api/portfolio/closed-positions")
        assert resp.status_code == 503
        assert "closed-positions fetch timed out" in resp.json()["detail"]
    finally:
        release.set()
