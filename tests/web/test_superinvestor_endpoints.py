from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from tradingagents.storage import ledger_store, news_store
from web.backend.main import app


class CapturingExecutor:
    def __init__(self):
        self.submissions = []

    def submit(self, fn, *args):
        self.submissions.append((fn, args))
        return None


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_NEWS_DB_PATH", str(tmp_path / "news.db"))
    monkeypatch.setenv("TRADINGAGENTS_LEDGER_DB_PATH", str(tmp_path / "ledger.db"))
    monkeypatch.delenv("TRADINGAGENTS_STORAGE", raising=False)
    with news_store.open_db(), ledger_store.open_db():
        pass
    executor = ThreadPoolExecutor(max_workers=2)
    app.state.digest_executor = executor
    try:
        yield TestClient(app)
    finally:
        executor.shutdown(wait=False)


def test_overview_ranks_external_candidates_and_portfolio_overlap(client, tmp_path):
    with news_store.open_db(tmp_path / "news.db") as conn:
        news_store.upsert_dataroma_activity(
            conn,
            guid="brk-2026q2",
            manager_code="BRK",
            manager_name="Berkshire Hathaway",
            filing_quarter="2026Q2",
            published_at="2026-08-12T14:00:00+00:00",
            source_url="https://www.dataroma.com/m/holdings.php?m=BRK",
            actions={"bought": ["AAPL", "DPZ"], "added": ["OXY"]},
        )
        news_store.upsert_dataroma_activity(
            conn,
            guid="sam-2026q2",
            manager_code="SAM",
            manager_name="SAM",
            filing_quarter="2026Q2",
            published_at="2026-08-11T14:00:00+00:00",
            source_url="https://www.dataroma.com/m/holdings.php?m=SAM",
            actions={"bought": ["DPZ"]},
        )
        news_store.replace_sec13f_holdings(
            conn,
            manager_code="BRK",
            filing_quarter="2026Q2",
            holdings=[
                {
                    "cusip": "25754A201",
                    "ticker": "DPZ",
                    "company_name": "Dominos Pizza Inc.",
                    "shares": 100,
                }
            ],
        )
    with ledger_store.open_db(tmp_path / "ledger.db") as conn:
        ledger_store.replace_positions_snapshot(
            conn,
            "2026-08-13",
            "U1",
            [
                {
                    "con_id": 1,
                    "symbol": "AAPL",
                    "asset_class": "STK",
                    "currency": "USD",
                    "quantity": 10,
                    "avg_cost_native": 100,
                    "avg_cost_base": 100,
                    "total_cost_basis_base": 1000,
                    "realized_pnl_ytd_base": 0,
                    "lots_json": "[]",
                }
            ],
        )

    response = client.get("/api/superinvestors/overview")

    assert response.status_code == 200
    payload = response.json()
    assert payload["opportunities"][0]["symbol"] == "DPZ"
    assert payload["opportunities"][0]["manager_count"] == 2
    assert payload["opportunities"][0]["action_counts"]["bought"] == 2
    assert payload["opportunities"][0]["sec_manager_count"] == 1
    aapl = next(row for row in payload["opportunities"] if row["symbol"] == "AAPL")
    assert aapl["owned"] is True
    assert [row["symbol"] for row in payload["portfolio_signals"]] == ["AAPL"]
    assert payload["stats"]["candidate_count"] == 2


def test_superinvestor_refresh_can_queue_while_youtube_pipeline_is_active(client, tmp_path):
    executor = CapturingExecutor()
    app.state.digest_executor = executor
    with news_store.open_db(tmp_path / "news.db") as conn:
        news_store.create_refresh_job(conn, ["youtube"], pipeline="youtube")

    response = client.post("/api/superinvestors/refresh")

    assert response.status_code == 200
    assert response.json()["status"] == "queued"
    assert len(executor.submissions) == 1


def test_superinvestor_routes_are_local_only_in_cloud_mode(client, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_STORAGE", "cloud")

    assert client.get("/api/superinvestors/overview").json() == {
        "available": False,
        "reason": "local-only",
    }
    assert client.post("/api/superinvestors/refresh").json() == {
        "available": False,
        "reason": "local-only",
    }
