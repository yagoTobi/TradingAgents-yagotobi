"""Error-envelope contract (S6).

Every raised ``HTTPException`` must surface the standard ``ErrorResponse``
envelope registered globally in ``web.backend.main``: a strict superset of the
historical ``{"detail": ...}`` body — ``detail`` stays present, an optional
``code`` is added — so existing clients keep working.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from tradingagents.storage import news_store
from web.backend.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_NEWS_DB_PATH", str(tmp_path / "news.db"))
    monkeypatch.delenv("TRADINGAGENTS_STORAGE", raising=False)
    with news_store.open_db(tmp_path / "news.db"):
        pass
    executor = ThreadPoolExecutor(max_workers=2)
    app.state.portfolio_executor = executor
    try:
        yield TestClient(app)
    finally:
        executor.shutdown(wait=False)


def test_unknown_job_id_returns_404_with_detail(client):
    resp = client.post("/api/analysis/does-not-exist/cancel")

    assert resp.status_code == 404
    body = resp.json()
    assert "detail" in body
    assert isinstance(body["detail"], str) and body["detail"]


def test_conflicting_refresh_returns_409_with_detail(client, tmp_path):
    with news_store.open_db(tmp_path / "news.db") as conn:
        news_store.create_refresh_job(conn, ["youtube"])

    resp = client.post("/api/digest/refresh")

    assert resp.status_code == 409
    body = resp.json()
    assert "detail" in body
    assert isinstance(body["detail"], str) and body["detail"]


def test_envelope_is_strict_superset_of_detail(client):
    resp = client.get("/api/digest/refresh/does-not-exist")

    assert resp.status_code == 404
    body = resp.json()
    assert set(body) >= {"detail"}
    assert body["detail"]
    assert "code" in body
    assert body["code"] is None
