"""Endpoint tests for subcategory taxonomy + holding-assign + bucket CRUD (T4).

Each test drives the FastAPI app through a ``TestClient`` backed by a fresh
seeded SQLite ledger DB. ``TRADINGAGENTS_LEDGER_DB_PATH`` points ``open_db`` at a
per-test temp file, and a fresh ``ThreadPoolExecutor`` is injected into
``app.state.portfolio_executor`` (the module singleton is shut down by lifespan
and cannot be reused across tests). Assignments are verified through the store's
own reader against the same temp DB, not a private endpoint.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from tradingagents.storage import ledger_store
from web.backend.main import app


@pytest.fixture
def db_client(tmp_path, monkeypatch):
    """TestClient with a fresh seeded ledger DB for each test."""
    monkeypatch.setenv("TRADINGAGENTS_LEDGER_DB_PATH", str(tmp_path / "test.db"))
    with ledger_store.open_db(tmp_path / "test.db") as _:
        pass
    executor = ThreadPoolExecutor(max_workers=2)
    app.state.portfolio_executor = executor
    try:
        yield TestClient(app)
    finally:
        executor.shutdown(wait=False)


def _mappings(tmp_path):
    with ledger_store.open_db(tmp_path / "test.db") as conn:
        return ledger_store.get_instrument_subcategories(conn)


def test_get_subcategories_returns_10_seeds(db_client):
    resp = db_client.get("/api/portfolio/subcategories")
    assert resp.status_code == 200
    subs = resp.json()["subcategories"]
    assert len(subs) == 10
    labels = [s["label"] for s in subs]
    assert "Global Core Equity" in labels
    assert "Unassigned" in labels


def test_assign_holding_sets_user_source(db_client, tmp_path):
    resp = db_client.put(
        "/api/portfolio/holdings/IE00B3RBWM25/subcategory",
        json={"subcategory_id": 1},
    )
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}

    mappings = _mappings(tmp_path)
    assert mappings["IE00B3RBWM25"]["subcategory_id"] == 1
    assert mappings["IE00B3RBWM25"]["source"] == "user"


def test_assign_holding_unknown_bucket_404(db_client):
    resp = db_client.put(
        "/api/portfolio/holdings/IE00B3RBWM25/subcategory",
        json={"subcategory_id": 9999},
    )
    assert resp.status_code == 404


def test_create_subcategory_success(db_client):
    resp = db_client.post(
        "/api/portfolio/subcategories",
        json={"label": "My Bucket", "color_hex": "#123456"},
    )
    assert resp.status_code == 200
    created = resp.json()
    assert created["id"] is not None
    assert created["label"] == "My Bucket"
    assert created["color_hex"] == "#123456"

    listing = db_client.get("/api/portfolio/subcategories").json()["subcategories"]
    assert "My Bucket" in [s["label"] for s in listing]


def test_create_subcategory_dup_409(db_client):
    resp = db_client.post(
        "/api/portfolio/subcategories",
        json={"label": "Gold", "color_hex": "#000000"},
    )
    assert resp.status_code == 409


def test_patch_subcategory_rename(db_client):
    resp = db_client.patch(
        "/api/portfolio/subcategories/6",
        json={"label": "Gold & Miners"},
    )
    assert resp.status_code == 200
    assert resp.json()["label"] == "Gold & Miners"


def test_patch_subcategory_unknown_404(db_client):
    resp = db_client.patch(
        "/api/portfolio/subcategories/9999",
        json={"label": "Nope"},
    )
    assert resp.status_code == 404


def test_delete_subcategory_reassigns_to_unassigned(db_client, tmp_path):
    created = db_client.post(
        "/api/portfolio/subcategories",
        json={"label": "Temp", "color_hex": "#000000"},
    ).json()
    bucket_id = created["id"]

    assign = db_client.put(
        "/api/portfolio/holdings/IE00B3RBWM25/subcategory",
        json={"subcategory_id": bucket_id},
    )
    assert assign.status_code == 200

    resp = db_client.delete(f"/api/portfolio/subcategories/{bucket_id}")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}

    mappings = _mappings(tmp_path)
    assert mappings["IE00B3RBWM25"]["label"] == "Unassigned"


def test_delete_unassigned_400(db_client):
    resp = db_client.delete("/api/portfolio/subcategories/10")
    assert resp.status_code == 400


def test_assign_instrument_key_with_sym_prefix(db_client, tmp_path):
    resp = db_client.put(
        "/api/portfolio/holdings/SYM%3AEUR.USD/subcategory",
        json={"subcategory_id": 9},
    )
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}

    mappings = _mappings(tmp_path)
    assert mappings["SYM:EUR.USD"]["subcategory_id"] == 9
