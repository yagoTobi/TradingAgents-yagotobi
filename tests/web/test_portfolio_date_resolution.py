"""Date-resolution tests for the portfolio read path.

``build_portfolio_payload`` resolves ``as_of_date=None`` to the freshest stored
``positions_snapshot`` so a weekend snapshot is not missed by
``build_cycle_context``'s business-day rollback. ``ledger_store.open_db`` is
monkeypatched to an in-memory sqlite so no real ledger DB is touched, and
``build_cycle_context`` is faked to capture the resolved date.
"""

from __future__ import annotations

import contextlib
import sqlite3

from tradingagents.cycle.context import CycleContext, PortfolioContext
from tradingagents.cycle.prices import PriceCache
from tradingagents.storage import ledger_store
from web.backend import portfolio as portfolio_mod


def _seeded_open_db(rows: list[tuple[str, str]]):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE positions_snapshot "
        "(as_of_date TEXT NOT NULL, account_id TEXT NOT NULL)"
    )
    conn.executemany(
        "INSERT INTO positions_snapshot (as_of_date, account_id) VALUES (?, ?)", rows
    )

    @contextlib.contextmanager
    def _open_db():
        yield conn

    return _open_db


def test_latest_snapshot_date_returns_max(monkeypatch):
    monkeypatch.setattr(
        ledger_store,
        "open_db",
        _seeded_open_db(
            [
                ("2026-07-17", "U1"),
                ("2026-07-18", "U1"),
                ("2026-05-08", "U1"),
                ("2026-12-31", "U2"),
            ]
        ),
    )
    assert portfolio_mod.latest_snapshot_date("U1") == "2026-07-18"


def test_latest_snapshot_date_none_when_empty(monkeypatch):
    monkeypatch.setattr(ledger_store, "open_db", _seeded_open_db([]))
    assert portfolio_mod.latest_snapshot_date("U1") is None


def test_build_payload_uses_latest_snapshot_date(monkeypatch):
    monkeypatch.setattr(
        portfolio_mod, "latest_snapshot_date", lambda account_id: "2026-07-18"
    )
    captured: dict = {}

    def _fake_build_cycle_context(**kwargs):
        captured.update(kwargs)
        positions = [
            {
                "symbol": "AAPL",
                "asset_class": "STK",
                "currency": "USD",
                "listing_exchange": "NASDAQ",
                "quantity": 10.0,
                "avg_cost_base": 100.0,
                "total_cost_basis_base": 1000.0,
                "realized_pnl_ytd_base": 0.0,
            }
        ]
        cache = PriceCache.__new__(PriceCache)
        cache.as_of_date = "2026-07-18"
        cache._cache = {("AAPL", "2026-07-18"): 200.0}
        cache._missing = []
        return CycleContext(
            portfolio=PortfolioContext(
                as_of_date="2026-07-18", account_id="U1", positions=positions
            ),
            prices=cache,
            memory=None,
            reconciled=True,
        )

    monkeypatch.setattr(portfolio_mod, "build_cycle_context", _fake_build_cycle_context)

    payload = portfolio_mod.build_portfolio_payload("U1", None)

    assert captured["as_of_date"] == "2026-07-18"
    assert captured["account_id"] == "U1"
    assert len(payload["positions"]) == 1
    assert payload["positions"][0]["symbol"] == "AAPL"
