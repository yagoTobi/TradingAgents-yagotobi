"""Tests for GET /api/portfolio/instrument/{key}/transactions (cockpit T24).

Coverage:
- fetch_instrument_transactions: ISIN key, SYM key, unknown, invalid key
- endpoint: 200 on success, 200-empty on error, 200-empty on timeout
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tradingagents.storage import ledger_store
from web.backend import portfolio_instrument_transactions as pit
from web.backend.main import app


# ── helpers ──────────────────────────────────────────────────────────────────


def _insert_trade(conn, *, isin=None, symbol="AAPL", account_id="U123",
                  buy_sell="BUY", trade_dt="2025-06-01", exec_suffix="001"):
    conn.execute(
        """
        INSERT OR IGNORE INTO ledger_trades (
            trade_id, ib_exec_id, ib_order_id, account_id, con_id,
            symbol, isin, asset_class, listing_exchange, executing_exchange,
            currency, quantity_signed, trade_price, proceeds, ib_commission,
            taxes, other_fees, fx_rate_to_base, base_currency,
            trade_dt, settle_dt, order_dt, open_close, lot_id, buy_sell,
            notes, source, source_run_id, ingested_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            f"{account_id}__{symbol}__EXEC{exec_suffix}",
            f"EXEC{exec_suffix}", None, account_id, 12345,
            symbol, isin, "STK", "NASDAQ", "NASDAQ",
            "USD", 10.0, 150.0, 1500.0, -1.5,
            0.0, 0.0, 1.0, "EUR",
            trade_dt, None, None, "O", None, buy_sell,
            None, "flex", "run001", time.time(),
        ),
    )


def _insert_ca(conn, *, isin=None, symbol="AAPL", account_id="U123",
               action_type="DIV", ex_date="2025-09-15"):
    action_id = f"{account_id}__{symbol}__{ex_date}__{action_type}"
    conn.execute(
        """
        INSERT OR IGNORE INTO ledger_corporate_actions (
            action_id, account_id, con_id, symbol, isin,
            action_type, ex_date, pay_date,
            ratio, cash_per_share, currency,
            quantity_delta, cash_delta, fx_rate_to_base,
            description, source, source_run_id, ingested_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            action_id, account_id, 12345, symbol, isin,
            action_type, ex_date, None,
            None, 0.25, "USD",
            None, 25.0, 1.0,
            "Cash dividend", "flex", "run001", time.time(),
        ),
    )


# ── fixtures ─────────────────────────────────────────────────────────────────


@pytest.fixture()
def tmp_db(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "ledger.db"
    monkeypatch.setenv("TRADINGAGENTS_LEDGER_DB_PATH", str(db_path))
    with ledger_store.open_db(db_path) as conn:
        _insert_trade(conn, isin="US0378331005", symbol="AAPL")
        _insert_trade(conn, symbol="VWCE", exec_suffix="002")
        _insert_ca(conn, isin="US0378331005", symbol="AAPL")
    return db_path


@pytest.fixture()
def client():
    executor = ThreadPoolExecutor(max_workers=2)
    app.state.portfolio_executor = executor
    try:
        yield TestClient(app)
    finally:
        executor.shutdown(wait=False)


# ── unit tests: fetch_instrument_transactions ─────────────────────────────────


def test_isin_key_returns_matching_trade(tmp_db):
    result = pit.fetch_instrument_transactions("US0378331005")
    assert len(result["trades"]) == 1
    assert result["trades"][0]["buy_sell"] == "BUY"
    assert result["trades"][0]["trade_dt"] == "2025-06-01"


def test_sym_key_returns_matching_trade(tmp_db):
    result = pit.fetch_instrument_transactions("SYM:VWCE")
    assert len(result["trades"]) == 1
    assert result["trades"][0]["trade_price"] == 150.0


def test_isin_key_returns_corporate_actions(tmp_db):
    result = pit.fetch_instrument_transactions("US0378331005")
    assert len(result["corporate_actions"]) == 1
    assert result["corporate_actions"][0]["action_type"] == "DIV"
    assert result["corporate_actions"][0]["cash_delta"] == 25.0


def test_unknown_instrument_returns_empty_lists(tmp_db):
    result = pit.fetch_instrument_transactions("SYM:UNKNOWN")
    assert result["trades"] == []
    assert result["corporate_actions"] == []
    assert result["instrument_key"] == "SYM:UNKNOWN"


def test_invalid_key_returns_empty_not_error():
    result = pit.fetch_instrument_transactions("../etc/passwd")
    assert result["trades"] == []
    assert result["corporate_actions"] == []


def test_invalid_key_with_space_returns_empty():
    result = pit.fetch_instrument_transactions("AAPL MSFT")
    assert result["trades"] == []


def test_instrument_key_echoed_back(tmp_db):
    result = pit.fetch_instrument_transactions("US0378331005")
    assert result["instrument_key"] == "US0378331005"


def test_isin_key_does_not_return_unrelated_instrument(tmp_db):
    result = pit.fetch_instrument_transactions("SYM:VWCE")
    for t in result["trades"]:
        assert t["trade_price"] == 150.0
    assert result["corporate_actions"] == []


def test_account_filter_restricts_results(tmp_db):
    result_filtered = pit.fetch_instrument_transactions("US0378331005", account_id="OTHER_ACCT")
    assert result_filtered["trades"] == []


def test_no_account_filter_returns_all_accounts(tmp_db):
    result = pit.fetch_instrument_transactions("US0378331005", account_id=None)
    assert len(result["trades"]) == 1


# ── endpoint tests ────────────────────────────────────────────────────────────


def _stub_result(instrument_key):
    return {
        "instrument_key": instrument_key,
        "trades": [
            {
                "trade_dt": "2025-06-01", "buy_sell": "BUY",
                "quantity_signed": 10.0, "trade_price": 150.0,
                "currency": "USD", "proceeds": 1500.0, "ib_commission": -1.5,
            }
        ],
        "corporate_actions": [],
    }


def test_endpoint_200_returns_trades(client, monkeypatch):
    monkeypatch.setattr(
        "web.backend.router_portfolio.fetch_instrument_transactions",
        lambda key, account_id=None: _stub_result(key),
    )
    resp = client.get("/api/portfolio/instrument/US0378331005/transactions")
    assert resp.status_code == 200
    body = resp.json()
    assert body["instrument_key"] == "US0378331005"
    assert len(body["trades"]) == 1
    assert body["trades"][0]["buy_sell"] == "BUY"


def test_endpoint_sym_key_url_encoded(client, monkeypatch):
    captured = {}

    def _capture(key, account_id=None):
        captured["key"] = key
        return pit.empty_instrument_transactions(key)

    monkeypatch.setattr("web.backend.router_portfolio.fetch_instrument_transactions", _capture)
    resp = client.get("/api/portfolio/instrument/SYM%3AAAPL/transactions")
    assert resp.status_code == 200
    assert captured.get("key") == "SYM:AAPL"


def test_endpoint_never_500_on_error(client, monkeypatch):
    def _raise(key, account_id=None):
        raise RuntimeError("db boom")

    monkeypatch.setattr("web.backend.router_portfolio.fetch_instrument_transactions", _raise)
    resp = client.get("/api/portfolio/instrument/US0378331005/transactions")
    assert resp.status_code == 200
    body = resp.json()
    assert body["trades"] == []
    assert body["corporate_actions"] == []


def test_endpoint_timeout_returns_empty(client, monkeypatch):
    import time as _time

    monkeypatch.setattr("web.backend.router_portfolio.PORTFOLIO_FETCH_TIMEOUT_S", 0.1)

    def _slow(key, account_id=None):
        _time.sleep(2.0)
        return _stub_result(key)

    monkeypatch.setattr("web.backend.router_portfolio.fetch_instrument_transactions", _slow)
    resp = client.get("/api/portfolio/instrument/US0378331005/transactions")
    assert resp.status_code == 200
    body = resp.json()
    assert body["trades"] == []
    assert body["instrument_key"] == "US0378331005"


def test_endpoint_empty_for_unknown_instrument(client, monkeypatch):
    monkeypatch.setattr(
        "web.backend.router_portfolio.fetch_instrument_transactions",
        lambda key, account_id=None: pit.empty_instrument_transactions(key),
    )
    resp = client.get("/api/portfolio/instrument/SYM%3AUNKNOWN/transactions")
    assert resp.status_code == 200
    assert resp.json()["trades"] == []
    assert resp.json()["corporate_actions"] == []
