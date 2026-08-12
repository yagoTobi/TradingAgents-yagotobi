"""Skeleton tests for GET /api/portfolio (cockpit-m2 T1).

Verifies the endpoint's safety contract:
  - lifespan wires ``app.state.portfolio_executor``
  - unresolvable account         -> 200 empty payload (never 500)
  - build_cycle_context raising  -> 200 empty payload (never 500)
  - build slower than the budget -> 503 with a defined body (never 500)

Endpoint tests inject a fresh ``ThreadPoolExecutor`` per test via the ``client``
fixture rather than driving the lifespan: the app's ``_portfolio_executor`` is a
module singleton that lifespan shutdown disables, so reusing it across tests
would raise "cannot schedule new futures after shutdown".
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from web.backend.main import app
from web.backend.portfolio_models import PortfolioResponse

EMPTY_PAYLOAD = PortfolioResponse().model_dump(mode="json", by_alias=True)


@pytest.fixture()
def client():
    executor = ThreadPoolExecutor(max_workers=2)
    app.state.portfolio_executor = executor
    try:
        yield TestClient(app)
    finally:
        executor.shutdown(wait=False)


def test_lifespan_sets_portfolio_executor():
    with TestClient(app):
        assert isinstance(app.state.portfolio_executor, ThreadPoolExecutor)


def test_no_account_returns_200_empty_payload(client, monkeypatch):
    monkeypatch.delenv("IBKR_ACCOUNT_ID", raising=False)

    def _db_unavailable(*args, **kwargs):
        raise RuntimeError("ledger db unavailable")

    monkeypatch.setattr("tradingagents.storage.ledger_store.open_db", _db_unavailable)

    def _should_not_run(**kwargs):
        raise ValueError("no account")

    monkeypatch.setattr("web.backend.portfolio.build_cycle_context", _should_not_run)

    resp = client.get("/api/portfolio")

    assert resp.status_code == 200
    assert resp.json() == EMPTY_PAYLOAD


def test_build_error_returns_200_not_500(client, monkeypatch):
    monkeypatch.setenv("IBKR_ACCOUNT_ID", "U-TEST-ACCT")

    def _raise(**kwargs):
        raise ValueError("no account")

    monkeypatch.setattr("web.backend.portfolio.build_cycle_context", _raise)

    resp = client.get("/api/portfolio")

    assert resp.status_code == 200
    assert resp.json() == EMPTY_PAYLOAD


def test_slow_build_times_out_503(client, monkeypatch):
    monkeypatch.setenv("IBKR_ACCOUNT_ID", "U-TEST-ACCT")
    release = threading.Event()

    def _slow(account_id, as_of_date=None):
        release.wait(timeout=30)
        return {
            "reconciled": True,
            "positions": [],
            "nav_eur": 0,
            "account_id": account_id,
        }

    monkeypatch.setattr("web.backend.router_portfolio.build_portfolio_payload", _slow)
    monkeypatch.setattr("web.backend.router_portfolio.PORTFOLIO_FETCH_TIMEOUT_S", 0.2)

    try:
        resp = client.get("/api/portfolio")
        assert resp.status_code == 503
        assert resp.json() == {"detail": "portfolio fetch timed out"}
    finally:
        release.set()


def test_portfolio_bundles_fast_closed_snapshot(client, monkeypatch):
    monkeypatch.setenv("IBKR_ACCOUNT_ID", "U-TEST-ACCT")
    monkeypatch.setattr(
        "web.backend.router_portfolio.build_portfolio_payload",
        lambda account_id, as_of_date=None: {
            "reconciled": True,
            "account_id": account_id,
            "as_of_date": "2026-08-12",
        },
    )
    calls: list[tuple[str | None, bool]] = []

    def _closed(account_id, *, enrich=True):
        calls.append((account_id, enrich))
        return {
            "matching_rule": "FIFO",
            "view": "management",
            "closed_positions": [],
            "unmatched_count": 0,
            "available": True,
            "reason": None,
        }

    monkeypatch.setattr(
        "web.backend.router_portfolio.build_closed_positions_payload",
        _closed,
    )

    resp = client.get("/api/portfolio")

    assert resp.status_code == 200
    assert resp.json()["closed_history"]["available"] is True
    assert calls == [("U-TEST-ACCT", False)]
