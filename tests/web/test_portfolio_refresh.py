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

import contextlib
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from tradingagents.default_config import DEFAULT_CONFIG
from web.backend.main import app
from web.backend.portfolio_refresh import (
    RefreshJobStore,
    run_portfolio_refresh_worker,
)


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


def _seeded_ledger_store_open_db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE flex_pulls "
        "(run_id TEXT, status TEXT, query_id INTEGER, pulled_at TEXT)"
    )
    conn.execute(
        "INSERT INTO flex_pulls (run_id, status, query_id, pulled_at) "
        "VALUES (?, ?, ?, ?)",
        ("RUN-123", "ok", 999, "2026-07-18T00:00:00"),
    )

    @contextlib.contextmanager
    def _open_db():
        yield conn

    return _open_db


def test_reconcile_failure_is_non_fatal(monkeypatch):
    monkeypatch.setattr("tradingagents.storage.ledger_pull.main", lambda argv: 0)
    monkeypatch.setattr("tradingagents.storage.ledger_snapshot.main", lambda argv: 0)
    monkeypatch.setattr("tradingagents.storage.ledger_reconcile.main", lambda argv: 1)
    monkeypatch.setattr(
        "tradingagents.storage.ledger_store.open_db", _seeded_ledger_store_open_db()
    )
    # Keep the real 5s inter-pull delay out of the test without removing it from source.
    monkeypatch.setattr("web.backend.portfolio_refresh.time.sleep", lambda s: None)

    store = RefreshJobStore()
    job = store.create()

    run_portfolio_refresh_worker(job.job_id, store, "U-TEST", "2026-07-18")

    j = store.get(job.job_id)
    assert j.status == "done"
    assert j.error is None
