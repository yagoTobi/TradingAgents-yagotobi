"""Endpoint tests for cloud-guarded watchlist CRUD (cockpit T28).

Each test drives the FastAPI app through a ``TestClient`` backed by a fresh
seeded SQLite ledger DB. ``TRADINGAGENTS_LEDGER_DB_PATH`` points ``open_db`` at a
per-test temp file, and a fresh ``ThreadPoolExecutor`` is injected into
``app.state.portfolio_executor`` (the module singleton is shut down by lifespan
and cannot be reused across tests).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from tradingagents.storage import ledger_store
from tradingagents.storage.ledger_store import MAX_THESIS_NOTE_LEN
from web.backend import router_watchlist as watchlist_mod
from web.backend.main import app


@pytest.fixture
def db_client(tmp_path, monkeypatch):
    """TestClient with a fresh seeded ledger DB for each test."""
    monkeypatch.setenv("TRADINGAGENTS_LEDGER_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.delenv("TRADINGAGENTS_STORAGE", raising=False)
    with ledger_store.open_db(tmp_path / "test.db"):
        pass
    executor = ThreadPoolExecutor(max_workers=2)
    app.state.portfolio_executor = executor
    try:
        yield TestClient(app)
    finally:
        executor.shutdown(wait=False)


def _create(db_client, **overrides):
    body = {"symbol": "VWCE", "thesis_note": "core global equity candidate"}
    body.update(overrides)
    return db_client.post("/api/portfolio/watchlist", json=body)


def test_create_returns_entry_shape(db_client):
    resp = _create(db_client, subcategory_id=1, trigger_price=105.5, trigger_direction="above")
    assert resp.status_code == 200
    entry = resp.json()
    assert entry["watchlist_id"] is not None
    assert entry["symbol"] == "VWCE"
    assert entry["instrument_key"] == "SYM:VWCE"
    assert entry["subcategory_id"] == 1
    assert entry["trigger_price"] == 105.5
    assert entry["trigger_direction"] == "above"
    assert entry["archived_at"] is None


def test_create_then_list_round_trip(db_client):
    created = _create(db_client, subcategory_id=1).json()
    listing = db_client.get("/api/portfolio/watchlist")
    assert listing.status_code == 200
    payload = listing.json()
    assert payload["total"] == 1
    assert payload["entries"][0]["watchlist_id"] == created["watchlist_id"]


def test_create_normalizes_symbol(db_client):
    resp = _create(db_client, symbol="  vwce ")
    assert resp.status_code == 200
    assert resp.json()["symbol"] == "VWCE"


def test_create_defaults_to_unassigned(db_client, tmp_path):
    resp = _create(db_client)
    assert resp.status_code == 200
    with ledger_store.open_db(tmp_path / "test.db") as conn:
        assert resp.json()["subcategory_id"] == ledger_store.get_unassigned_id(conn)


def test_update_edits_fields(db_client):
    created = _create(db_client, subcategory_id=1, trigger_price=10.0, trigger_direction="above").json()
    resp = db_client.patch(
        f"/api/portfolio/watchlist/{created['watchlist_id']}",
        json={"thesis_note": "revised thesis", "trigger_price": None, "trigger_direction": None},
    )
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["thesis_note"] == "revised thesis"
    assert updated["trigger_price"] is None
    assert updated["trigger_direction"] is None


def test_delete_round_trip(db_client):
    created = _create(db_client).json()
    resp = db_client.delete(f"/api/portfolio/watchlist/{created['watchlist_id']}")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
    assert db_client.get("/api/portfolio/watchlist").json()["total"] == 0


def test_duplicate_same_bucket_returns_409(db_client):
    assert _create(db_client, subcategory_id=1).status_code == 200
    dup = _create(db_client, subcategory_id=1)
    assert dup.status_code == 409


def test_same_symbol_different_bucket_allowed(db_client):
    assert _create(db_client, subcategory_id=1).status_code == 200
    assert _create(db_client, subcategory_id=4).status_code == 200
    assert db_client.get("/api/portfolio/watchlist").json()["total"] == 2


def test_create_unknown_bucket_404(db_client):
    resp = _create(db_client, subcategory_id=9999)
    assert resp.status_code == 404


def test_create_empty_symbol_422(db_client):
    resp = _create(db_client, symbol="   ")
    assert resp.status_code == 422


def test_create_path_traversal_symbol_422(db_client):
    resp = _create(db_client, symbol="../../etc/passwd")
    assert resp.status_code == 422


def test_create_path_traversal_isin_422(db_client):
    resp = _create(db_client, isin="../../etc/passwd")
    assert resp.status_code == 422


def test_create_empty_thesis_422(db_client):
    resp = _create(db_client, thesis_note="   ")
    assert resp.status_code == 422


def test_create_oversized_thesis_422(db_client):
    resp = _create(db_client, thesis_note="x" * (MAX_THESIS_NOTE_LEN + 1))
    assert resp.status_code == 422


def test_create_invalid_trigger_direction_422(db_client):
    resp = _create(db_client, trigger_direction="sideways")
    assert resp.status_code == 422


def test_update_unknown_entry_404(db_client):
    resp = db_client.patch("/api/portfolio/watchlist/9999", json={"thesis_note": "x"})
    assert resp.status_code == 404


def test_update_move_collision_409(db_client):
    _create(db_client, subcategory_id=1)
    mover = _create(db_client, subcategory_id=4).json()
    resp = db_client.patch(
        f"/api/portfolio/watchlist/{mover['watchlist_id']}", json={"subcategory_id": 1}
    )
    assert resp.status_code == 409


def test_update_invalid_trigger_direction_422(db_client):
    created = _create(db_client).json()
    resp = db_client.patch(
        f"/api/portfolio/watchlist/{created['watchlist_id']}", json={"trigger_direction": "up"}
    )
    assert resp.status_code == 422


def test_delete_unknown_404(db_client):
    resp = db_client.delete("/api/portfolio/watchlist/9999")
    assert resp.status_code == 404


def test_cloud_mode_short_circuits_all_watchlist_routes_without_work(db_client, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_STORAGE", "cloud")
    calls = {"open_db": 0}
    original_open_db = ledger_store.open_db

    def open_db_spy(*args, **kwargs):
        calls["open_db"] += 1
        return original_open_db(*args, **kwargs)

    monkeypatch.setattr(watchlist_mod.ledger_store, "open_db", open_db_spy)

    responses = [
        db_client.get("/api/portfolio/watchlist"),
        db_client.post("/api/portfolio/watchlist", json={"symbol": "VWCE", "thesis_note": "t"}),
        db_client.patch("/api/portfolio/watchlist/1", json={"thesis_note": "t"}),
        db_client.delete("/api/portfolio/watchlist/1"),
    ]

    assert [r.status_code for r in responses] == [200, 200, 200, 200]
    assert [r.json() for r in responses] == [
        {"available": False, "reason": "local-only"},
        {"available": False, "reason": "local-only"},
        {"available": False, "reason": "local-only"},
        {"available": False, "reason": "local-only"},
    ]
    assert calls == {"open_db": 0}
