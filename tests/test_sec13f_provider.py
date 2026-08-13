from __future__ import annotations

import pytest

from tradingagents.dataflows.sec13f import (
    EdgarTools13FProvider,
    Sec13FFetchResult,
    Sec13FHolding,
    Sec13FSnapshot,
    refresh_sec13f,
)
from tradingagents.storage import news_store


class FakeProvider:
    def fetch_recent(self, cik: str, *, limit: int = 2) -> Sec13FFetchResult:
        assert cik == "0001067983"
        assert limit == 2
        return Sec13FFetchResult(
            status="ok",
            snapshots=(
                Sec13FSnapshot(
                    filing_quarter="2026Q2",
                    holdings=(
                        Sec13FHolding(
                            cusip="037833100",
                            ticker="AAPL",
                            company_name="Apple Inc.",
                            shares=100,
                            value_usd=20_000,
                            weight_pct=25,
                        ),
                    ),
                    filed_at="2026-08-12",
                ),
            ),
        )


@pytest.mark.unit
def test_refresh_sec13f_uses_provider_boundary_and_persists_holdings(tmp_path):
    with news_store.open_db(tmp_path / "news.db") as conn:
        news_store.upsert_dataroma_manager(
            conn,
            manager_code="BRK",
            display_name="Berkshire Hathaway",
            sec_cik="0001067983",
        )
        counts = refresh_sec13f(conn, provider=FakeProvider())
        rows = news_store.list_sec13f_holdings(conn)

    assert counts["configured_managers"] == 1
    assert counts["refreshed_managers"] == 1
    assert counts["holdings"] == 1
    assert rows[0]["ticker"] == "AAPL"
    assert rows[0]["filing_quarter"] == "2026Q2"


@pytest.mark.unit
def test_edgartools_provider_degrades_when_optional_dependency_is_missing(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def missing_edgar(name, *args, **kwargs):
        if name == "edgar":
            raise ImportError("not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", missing_edgar)
    result = EdgarTools13FProvider().fetch_recent("0001067983")

    assert result.status == "unavailable"
    assert "tradingagents[sec13f]" in (result.reason or "")
