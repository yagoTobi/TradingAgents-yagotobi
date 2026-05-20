"""Unit tests for tradingagents/cycle/show.py — Typer CLI smoke tests.

Wave 0: stubs. Wave 2 (this file post-Task-3): filled bodies.
Uses typer.testing.CliRunner — first project test to do so (PATTERNS.md
"No Analog Found" — but CliRunner is a transitive dep via typer 0.25.1).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from typer.testing import CliRunner


runner = CliRunner()


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "ledger.db"


# ---------------------------------------------------------------------------
# Shared seed helpers (signatures verified against ledger_store.py:411 + :441)
# ---------------------------------------------------------------------------


def _trade_row(
    *,
    account_id: str = "U1",
    con_id: int = 1,
    symbol: str = "AAPL",
    qty: float = 10.0,
    price: float = 100.0,
    ib_exec_id: str = "EX-1",
    trade_dt: str = "2026-04-24 10:00:00",
):
    """Inlined from tests/test_ledger_store.py:32 _trade() factory."""
    from tradingagents.dataflows.ibkr.models import (
        AssetClass,
        BuySell,
        OpenClose,
        TradeRow,
    )

    return TradeRow(
        account_id=account_id,
        ib_exec_id=ib_exec_id,
        con_id=con_id,
        symbol=symbol,
        asset_class=AssetClass.STK,
        currency="USD",
        base_currency="EUR",
        quantity_signed=qty,
        trade_price=price,
        proceeds=-qty * price,
        ib_commission=-1.0,
        fx_rate_to_base=0.9,
        trade_dt=trade_dt,
        buy_sell=BuySell.BUY if qty >= 0 else BuySell.SELL,
        source="flex_tcf",
        source_run_id="run-1",
        ingested_at=time.time(),
        open_close=OpenClose.OPEN,
    )


def _seed_minimal_db(
    db_path: Path,
    *,
    reconciled: bool,
    as_of: str = "2026-05-15",
):
    """Seed db_path with one STK position + matching trade + recon row.

    Uses VERIFIED signatures (ledger_store.py:411 + :441):
      - replace_positions_snapshot(conn, as_of_date, account_id, rows) [positional]
      - write_reconciliation(conn, rows) [2 args; row dicts carry
        as_of_date/account_id/reconciled_at/severity/delta inline]
    """
    from tradingagents.storage import ledger_store

    with ledger_store.open_db(db_path) as conn:
        ledger_store.replace_positions_snapshot(
            conn,
            as_of,        # positional as_of_date
            "U1",         # positional account_id
            [
                {
                    "con_id": 1,
                    "symbol": "AAPL",
                    "asset_class": "STK",
                    "currency": "USD",
                    "listing_exchange": "NASDAQ",
                    "isin": None,
                    "quantity": 10.0,
                    "avg_cost_native": 150.0,
                    "avg_cost_base": 135.0,
                    "total_cost_basis_base": 1350.0,
                    "realized_pnl_ytd_base": 0.0,
                    "lots_json": "[]",
                }
            ],
        )
        # Insert a matching trade so SQ-0 anti-join doesn't auto-exclude this con_id.
        ledger_store.insert_trades(conn, [_trade_row()])
        # write_reconciliation takes ONLY (conn, rows). Each row dict must carry
        # as_of_date, account_id, reconciled_at, severity, delta inline.
        ledger_store.write_reconciliation(
            conn,
            [
                {
                    "reconciled_at": time.time(),
                    "as_of_date": as_of,
                    "account_id": "U1",
                    "con_id": 1,
                    "symbol": "AAPL",
                    "ledger_qty": 10.0,
                    "ibkr_qty": 10.0 if reconciled else 9.0,
                    "delta": 0.0 if reconciled else 1.0,
                    "severity": "OK" if reconciled else "BLOCKER",
                    "notes": "",
                }
            ],
        )


def _patch_db(monkeypatch, db_path: Path) -> None:
    """Redirect _default_db_path resolution to db_path for the test.

    Both `tradingagents.storage.ledger_store._default_db_path` (used by
    `build_cycle_context` via `open_db()`) and the same symbol re-imported
    at module top of `tradingagents.cycle.show` (used by `_check_db_exists`)
    must be patched.
    """
    from tradingagents.storage import ledger_store
    monkeypatch.setattr(ledger_store, "_default_db_path", lambda: db_path)
    from tradingagents.cycle import show as show_mod
    monkeypatch.setattr(show_mod, "_default_db_path", lambda: db_path)


def _patch_prices(monkeypatch, price: float = 175.0) -> None:
    """Stub yfinance — Wave 1 already imports load_ohlcv at module top."""
    import pandas as pd
    from tradingagents.cycle import prices as prices_mod

    monkeypatch.setattr(
        prices_mod,
        "load_ohlcv",
        lambda sym, d: pd.DataFrame(
            {"Date": [pd.Timestamp(d)], "Close": [price]}
        ),
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_show_renders_summary(db_path, monkeypatch):
    from tradingagents.cycle.show import cycle_app

    _seed_minimal_db(db_path, reconciled=True)
    _patch_db(monkeypatch, db_path)
    _patch_prices(monkeypatch)
    # Typer collapses a single-command Typer app to that command's CLI when
    # invoked directly via CliRunner — do NOT pass "show" first.
    result = runner.invoke(
        cycle_app, ["--date", "2026-05-15", "--account", "U1"]
    )
    assert result.exit_code == 0, result.stdout
    assert "Reconciled" in result.stdout
    assert "AAPL" in result.stdout


@pytest.mark.unit
def test_exit_code_unreconciled(db_path, monkeypatch):
    from tradingagents.cycle.show import cycle_app

    _seed_minimal_db(db_path, reconciled=False)
    _patch_db(monkeypatch, db_path)
    _patch_prices(monkeypatch)
    # Typer collapses a single-command Typer app to that command's CLI when
    # invoked directly via CliRunner — do NOT pass "show" first.
    result = runner.invoke(
        cycle_app, ["--date", "2026-05-15", "--account", "U1"]
    )
    assert result.exit_code == 1


@pytest.mark.unit
def test_explicit_date_no_walkback(db_path, monkeypatch):
    from tradingagents.cycle import show as show_mod

    _seed_minimal_db(db_path, reconciled=True, as_of="2026-05-16")  # Saturday
    _patch_db(monkeypatch, db_path)
    _patch_prices(monkeypatch)

    captured: dict = {}
    real_build = show_mod.build_cycle_context

    def spy_build(*, as_of_date, account_id):
        captured["as_of_date"] = as_of_date
        return real_build(as_of_date=as_of_date, account_id=account_id)

    monkeypatch.setattr(show_mod, "build_cycle_context", spy_build)

    runner.invoke(
        show_mod.cycle_app,
        ["--date", "2026-05-16", "--account", "U1"],
    )
    assert captured["as_of_date"] == "2026-05-16", (
        "D-11: literal date passthrough required"
    )


@pytest.mark.unit
def test_json_output_schema(db_path, monkeypatch):
    from tradingagents.cycle.show import cycle_app

    _seed_minimal_db(db_path, reconciled=True)
    _patch_db(monkeypatch, db_path)
    _patch_prices(monkeypatch)
    result = runner.invoke(
        cycle_app,
        ["--date", "2026-05-15", "--account", "U1", "--json"],
    )
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    expected_keys = {
        "as_of_date",
        "reconciled",
        "position_count",
        "nav_eur",
        "price_coverage_pct",
        "missing_prices",
    }
    assert set(payload.keys()) == expected_keys, (
        f"D-13 schema mismatch: got {set(payload.keys())}"
    )
    assert isinstance(payload["missing_prices"], list)
    assert isinstance(payload["reconciled"], bool)


@pytest.mark.unit
def test_exit_2_on_missing_db(tmp_path, monkeypatch):
    from tradingagents.cycle.show import cycle_app
    from tradingagents.cycle import show as show_mod

    nonexistent = tmp_path / "absent" / "ledger.db"
    monkeypatch.setattr(show_mod, "_default_db_path", lambda: nonexistent)
    # Typer collapses a single-command Typer app to that command's CLI when
    # invoked directly via CliRunner — do NOT pass "show" first.
    result = runner.invoke(
        cycle_app, ["--date", "2026-05-15", "--account", "U1"]
    )
    assert result.exit_code == 2
    assert "ledger" in result.stdout.lower()
    # T-02-04: no Python traceback in stdout
    assert "Traceback" not in result.stdout


@pytest.mark.unit
def test_invalid_date_format_exits_2(db_path, monkeypatch):
    from tradingagents.cycle.show import cycle_app

    _patch_db(monkeypatch, db_path)
    # Touch the path so _check_db_exists doesn't trip first
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.touch()
    result = runner.invoke(
        cycle_app, ["--date", "not-a-date", "--account", "U1"]
    )
    assert result.exit_code == 2
    assert (
        "invalid" in result.stdout.lower()
        or "date" in result.stdout.lower()
    )
    assert "Traceback" not in result.stdout
