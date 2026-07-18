"""Tests for the Flex refresh endpoints (cockpit-m2 T9).

Covers the safety + security contract of ``/api/portfolio/refresh``:
  - unconfigured Flex          -> 200 {"available": false} on GET and POST (never 500/404)
  - configured Flex            -> GET 200 {"available": true}; POST 200 {job_id, status:"queued"}
  - unknown job_id             -> 404
  - the token value is never echoed back in any response body

The background worker is monkeypatched to a no-op so no live IBKR Flex call is
made and no ledger DB is mutated; the executor is injected per-test (mirroring
``test_portfolio_skeleton``) because the app's module-singleton pool is disabled
by lifespan shutdown.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from tradingagents.default_config import DEFAULT_CONFIG
from web.backend.main import app


@pytest.fixture()
def client():
    executor = ThreadPoolExecutor(max_workers=2)
    app.state.portfolio_executor = executor
    try:
        yield TestClient(app)
    finally:
        executor.shutdown(wait=False)


def _noop_worker(job_id, store, account_id, as_of):
    return None


def test_refresh_unavailable_when_no_token(client, monkeypatch):
    monkeypatch.delenv("IBKR_FLEX_TOKEN", raising=False)
    monkeypatch.setitem(DEFAULT_CONFIG, "ibkr_flex_token", None)

    get_resp = client.get("/api/portfolio/refresh")
    assert get_resp.status_code == 200
    assert get_resp.json()["available"] is False

    post_resp = client.post("/api/portfolio/refresh")
    assert post_resp.status_code == 200
    assert post_resp.json()["available"] is False


def test_refresh_available_check(client, monkeypatch):
    monkeypatch.setitem(DEFAULT_CONFIG, "ibkr_flex_token", "tok")
    monkeypatch.setitem(DEFAULT_CONFIG, "ibkr_flex_query_id_tcf", "123")

    resp = client.get("/api/portfolio/refresh")

    assert resp.status_code == 200
    assert resp.json()["available"] is True
    assert "tok" not in resp.text


def test_post_refresh_returns_job_id(client, monkeypatch):
    monkeypatch.setitem(DEFAULT_CONFIG, "ibkr_flex_token", "tok")
    monkeypatch.setitem(DEFAULT_CONFIG, "ibkr_flex_query_id_tcf", "123")
    monkeypatch.setenv("IBKR_ACCOUNT_ID", "U-TEST-ACCT")
    monkeypatch.setattr(
        "web.backend.router_portfolio.run_portfolio_refresh_worker", _noop_worker
    )

    resp = client.post("/api/portfolio/refresh")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "queued"
    assert body["job_id"]
    assert "tok" not in resp.text


def test_get_refresh_status_queued(client, monkeypatch):
    monkeypatch.setitem(DEFAULT_CONFIG, "ibkr_flex_token", "tok")
    monkeypatch.setitem(DEFAULT_CONFIG, "ibkr_flex_query_id_tcf", "123")
    monkeypatch.setenv("IBKR_ACCOUNT_ID", "U-TEST-ACCT")
    monkeypatch.setattr(
        "web.backend.router_portfolio.run_portfolio_refresh_worker", _noop_worker
    )

    job_id = client.post("/api/portfolio/refresh").json()["job_id"]

    resp = client.get(f"/api/portfolio/refresh/{job_id}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["job_id"] == job_id
    assert body["status"] == "queued"
    assert body["error"] is None


def test_get_refresh_status_not_found(client):
    resp = client.get("/api/portfolio/refresh/nonexistent-id")

    assert resp.status_code == 404
