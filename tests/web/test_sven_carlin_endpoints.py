from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from web.backend.main import app


@pytest.fixture
def sven_carlin_client(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_SVEN_CARLIN_DATA_PATH", str(tmp_path))

    (tmp_path / "meta").mkdir()
    (tmp_path / "stocks").mkdir()
    (tmp_path / "portfolios").mkdir()
    (tmp_path / "timeline").mkdir()
    (tmp_path / "valuations").mkdir()

    (tmp_path / "meta" / "coverage.json").write_text(
        json.dumps([{"ticker": "MELI", "priceOrMktCap": 2000, "ratio": 0.5}])
    )
    (tmp_path / "meta" / "philosophy.json").write_text(json.dumps({"summary": "Buy value."}))
    (tmp_path / "meta" / "quadrant.json").write_text(json.dumps({"points": []}))
    (tmp_path / "meta" / "ftse-aim.json").write_text(json.dumps({"notes": []}))

    (tmp_path / "stocks" / "MELI.json").write_text(
        json.dumps({"ticker": "MELI", "name": "MercadoLibre, Inc.", "lynchType": "Good"})
    )
    (tmp_path / "stocks" / "MELI.mdx").write_text(
        "---\ntitle: MercadoLibre\nanalysisDate: 2026-03-25\n---\n\n## The Business\n\nLatAm e-commerce leader."
    )
    (tmp_path / "stocks" / "RHIM.json").write_text(
        json.dumps({"ticker": "RHIM", "name": "RHI Magnesita N.V.", "lynchType": "Cycle"})
    )

    (tmp_path / "portfolios" / "model.json").write_text(
        json.dumps({"id": "model", "name": "Model Portfolio"})
    )

    (tmp_path / "timeline" / "events.json").write_text(
        json.dumps(
            [
                {"date": "2026-01-05", "ticker": None, "title": "Model Portfolio Update"},
                {"date": "2026-01-08", "ticker": "MELI", "title": "MercadoLibre note"},
            ]
        )
    )

    (tmp_path / "valuations" / "excel.json").write_text(json.dumps({"rows": [1, 2, 3]}))

    return TestClient(app)


def test_coverage_returns_watchlist(sven_carlin_client):
    response = sven_carlin_client.get("/api/sven-carlin/coverage")

    assert response.status_code == 200
    assert response.json()["items"] == [{"ticker": "MELI", "priceOrMktCap": 2000, "ratio": 0.5}]


def test_philosophy_combines_meta_files(sven_carlin_client):
    response = sven_carlin_client.get("/api/sven-carlin/philosophy")

    assert response.status_code == 200
    payload = response.json()
    assert payload["philosophy"] == {"summary": "Buy value."}
    assert payload["quadrant"] == {"points": []}
    assert payload["ftse_aim"] == {"notes": []}


def test_list_stocks_returns_all_profiles_sorted(sven_carlin_client):
    response = sven_carlin_client.get("/api/sven-carlin/stocks")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 2
    assert [item["ticker"] for item in payload["items"]] == ["MELI", "RHIM"]


def test_get_stock_includes_parsed_mdx_writeup(sven_carlin_client):
    response = sven_carlin_client.get("/api/sven-carlin/stocks/MELI")

    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "MercadoLibre, Inc."
    assert payload["writeup"]["frontmatter"] == {
        "title": "MercadoLibre",
        "analysisDate": "2026-03-25",
    }
    assert "LatAm e-commerce leader." in payload["writeup"]["body"]


def test_get_stock_without_mdx_has_null_writeup(sven_carlin_client):
    response = sven_carlin_client.get("/api/sven-carlin/stocks/RHIM")

    assert response.status_code == 200
    assert response.json()["writeup"] is None


def test_get_stock_is_case_insensitive(sven_carlin_client):
    response = sven_carlin_client.get("/api/sven-carlin/stocks/meli")

    assert response.status_code == 200
    assert response.json()["ticker"] == "MELI"


def test_get_unknown_stock_returns_404(sven_carlin_client):
    response = sven_carlin_client.get("/api/sven-carlin/stocks/NOPE")

    assert response.status_code == 404


def test_list_portfolios_returns_all(sven_carlin_client):
    response = sven_carlin_client.get("/api/sven-carlin/portfolios")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["items"][0]["id"] == "model"


def test_timeline_returns_all_events_by_default(sven_carlin_client):
    response = sven_carlin_client.get("/api/sven-carlin/timeline")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 2
    assert len(payload["items"]) == 2


def test_timeline_filters_by_ticker(sven_carlin_client):
    response = sven_carlin_client.get("/api/sven-carlin/timeline?ticker=meli")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["items"]) == 1
    assert payload["items"][0]["title"] == "MercadoLibre note"


def test_valuations_returns_raw_data(sven_carlin_client):
    response = sven_carlin_client.get("/api/sven-carlin/valuations")

    assert response.status_code == 200
    assert response.json()["data"] == {"rows": [1, 2, 3]}
