"""Behaviour tests for cli/ledger.py READ commands (positions / trades / drift).

Each test runs against a temp SQLite ledger seeded via the real schema
(``TRADINGAGENTS_LEDGER_DB_PATH`` points open_db at tmp_path). Commands are
driven through Typer's CliRunner so option defaults resolve, and the ``--json``
paths give deterministic, parseable output. The drift command's XML parse is
stubbed (the real Flex parser is not the unit under test); the primary
assertions are on the computed drift deltas and causes, not on the stub.
"""

import json
import time
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from cli.ledger import show_app
from tradingagents.storage.ledger_store import open_db

pytestmark = pytest.mark.unit

runner = CliRunner()

_AS_OF = "2026-01-15"
_ACCOUNT = "U1"


@pytest.fixture
def ledger_env(tmp_path, monkeypatch):
    """Point open_db at a temp DB and initialise the schema."""
    monkeypatch.setenv("TRADINGAGENTS_LEDGER_DB_PATH", str(tmp_path / "ledger.db"))
    with open_db():
        pass  # first open() creates the schema
    return tmp_path


def _seed_positions(rows):
    with open_db() as conn:
        conn.executemany(
            "INSERT INTO positions_snapshot ("
            "as_of_date, account_id, con_id, symbol, isin, asset_class, "
            "listing_exchange, currency, quantity, avg_cost_native, avg_cost_base, "
            "total_cost_basis_base, realized_pnl_ytd_base, lots_json"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )


def _pos(con_id, symbol, qty, cost_basis, pnl=0.0):
    return (
        _AS_OF, _ACCOUNT, con_id, symbol, None, "STK", "NASDAQ", "USD",
        qty, 100.0, 100.0, cost_basis, pnl, "[]",
    )


def _seed_trades(rows):
    with open_db() as conn:
        conn.executemany(
            "INSERT INTO ledger_trades ("
            "trade_id, ib_exec_id, account_id, con_id, symbol, asset_class, currency, "
            "quantity_signed, trade_price, proceeds, ib_commission, taxes, other_fees, "
            "fx_rate_to_base, base_currency, trade_dt, buy_sell, open_close, "
            "source, source_run_id, ingested_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )


def _trade(con_id, symbol, trade_dt, buy_sell="BUY", qty=10.0, price=100.0):
    return (
        f"{_ACCOUNT}__{con_id}__{trade_dt}", f"exec-{con_id}-{trade_dt}", _ACCOUNT, con_id,
        symbol, "STK", "USD", qty, price, qty * price, 1.0, 0.0, 0.0,
        1.0, "EUR", trade_dt, buy_sell, "O", "flex", "run-1", time.time(),
    )


def _seed_flex_pull(xml_path, run_id="pull-1", query_id=1234, position_count=3):
    with open_db() as conn:
        conn.execute(
            "INSERT INTO flex_pulls (run_id, query_id, pulled_at, xml_path, "
            "xml_sha256, position_count, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (run_id, query_id, 1_700_000_000.0, str(xml_path), "", position_count, "ok"),
        )


# ── positions ────────────────────────────────────────────────────────────────


def test_show_positions_json_lists_seeded_rows(ledger_env):
    _seed_positions([_pos(1, "AAPL", 10, 1000.0), _pos(2, "MSFT", 5, 500.0)])

    result = runner.invoke(show_app, ["positions", "--json"])

    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["as_of_date"] == _AS_OF
    assert data["position_count"] == 2
    assert data["total_cost_basis_base_eur"] == 1500.0
    assert {p["symbol"] for p in data["positions"]} == {"AAPL", "MSFT"}


def test_show_positions_top_limits_rows(ledger_env):
    _seed_positions(
        [_pos(1, "AAPL", 10, 1000.0), _pos(2, "MSFT", 5, 500.0), _pos(3, "IBM", 1, 100.0)]
    )

    result = runner.invoke(show_app, ["positions", "--json", "--top", "2"])

    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["position_count"] == 2
    # Ordered by cost basis desc -> the 100.0 IBM row is dropped.
    assert "IBM" not in {p["symbol"] for p in data["positions"]}


def test_show_positions_no_rows_exits_nonzero(ledger_env):
    result = runner.invoke(show_app, ["positions", "--json"])
    assert result.exit_code == 1


# ── trades ───────────────────────────────────────────────────────────────────


def test_show_trades_json_lists_seeded_rows(ledger_env):
    _seed_trades(
        [_trade(1, "AAPL", "2026-01-10"), _trade(2, "MSFT", "2026-01-11", buy_sell="SELL")]
    )

    result = runner.invoke(show_app, ["trades", "--json"])

    assert result.exit_code == 0
    rows = json.loads(result.output)
    assert {r["symbol"] for r in rows} == {"AAPL", "MSFT"}


def test_show_trades_symbol_filter(ledger_env):
    _seed_trades([_trade(1, "AAPL", "2026-01-10"), _trade(2, "MSFT", "2026-01-11")])

    result = runner.invoke(show_app, ["trades", "--json", "--symbol", "aapl"])

    assert result.exit_code == 0
    rows = json.loads(result.output)
    assert [r["symbol"] for r in rows] == ["AAPL"]


def test_show_trades_no_match_exits_nonzero(ledger_env):
    result = runner.invoke(show_app, ["trades", "--json", "--symbol", "NOPE"])
    assert result.exit_code == 1


# ── drift ────────────────────────────────────────────────────────────────────


def _stub_parser(monkeypatch, positions):
    parsed = SimpleNamespace(
        positions=[
            SimpleNamespace(con_id=c, symbol=s, quantity=q, report_date=_AS_OF)
            for c, s, q in positions
        ]
    )
    monkeypatch.setattr(
        "tradingagents.dataflows.ibkr.flex_parser.parse_activity_xml",
        lambda xml, **kw: parsed,
    )


def test_show_drift_reports_deltas_and_causes(ledger_env, monkeypatch):
    xml = ledger_env / "activity.xml"
    xml.write_bytes(b"<FlexQueryResponse/>")
    _seed_flex_pull(xml)
    _seed_positions(
        [
            _pos(1, "AAPL", 10, 1000.0),  # matches broker -> no drift
            _pos(2, "MSFT", 3, 300.0),    # both, has trades -> incomplete history
            _pos(3, "GOOG", 4, 400.0),    # ledger only -> broker doesn't report
            _pos(5, "NVDA", 2, 200.0),    # both, no trades -> pre-Flex purchase
        ]
    )
    _seed_trades([_trade(2, "MSFT", "2026-01-05")])  # only MSFT has a trade
    _stub_parser(
        monkeypatch,
        positions=[(1, "AAPL", 10), (2, "MSFT", 5), (4, "TSLA", 7), (5, "NVDA", 8)],
    )

    result = runner.invoke(show_app, ["drift", "--json"])

    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["as_of_date"] == _AS_OF
    assert data["broker_pull_run_id"] == "pull-1"
    assert data["drift_count"] == 4

    by_symbol = {d["symbol"]: d for d in data["drift"]}
    assert by_symbol["MSFT"]["delta"] == 2 and "incomplete" in by_symbol["MSFT"]["cause"]
    assert by_symbol["GOOG"]["delta"] == -4 and "ledger only" in by_symbol["GOOG"]["cause"]
    assert by_symbol["TSLA"]["delta"] == 7 and "broker only" in by_symbol["TSLA"]["cause"]
    assert by_symbol["NVDA"]["delta"] == 6 and "pre-Flex" in by_symbol["NVDA"]["cause"]


def test_show_drift_no_drift_when_broker_matches_ledger(ledger_env, monkeypatch):
    xml = ledger_env / "activity.xml"
    xml.write_bytes(b"<FlexQueryResponse/>")
    _seed_flex_pull(xml)
    _seed_positions([_pos(1, "AAPL", 10, 1000.0), _pos(2, "MSFT", 5, 500.0)])
    _stub_parser(monkeypatch, positions=[(1, "AAPL", 10), (2, "MSFT", 5)])

    result = runner.invoke(show_app, ["drift", "--json"])

    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["drift_count"] == 0
    assert data["drift"] == []


def test_show_drift_no_activity_pull_exits_two(ledger_env):
    # No flex_pulls seeded at all.
    result = runner.invoke(show_app, ["drift", "--json"])
    assert result.exit_code == 2
