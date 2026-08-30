"""Tests for the append-only ledger SQLite store.

Covers schema bootstrap, idempotent inserts, deterministic id derivation,
and the atomicity guarantee of ``write_pull_result`` (rolls back on
failure mid-transaction).
"""
from __future__ import annotations

import time
from pathlib import Path

import pytest

from tradingagents.dataflows.ibkr.models import (
    AssetClass,
    BuySell,
    CashFlow,
    CashFlowType,
    CorporateAction,
    CorporateActionType,
    EquitySummary,
    FlexPullResult,
    FxRate,
    InstrumentInfo,
    NavChange,
    OpenClose,
    Position,
    TradeRow,
)
from tradingagents.storage import ledger_store


def _trade(ib_exec_id: str = "EX-1", *, qty: float = 10.0, price: float = 100.0,
           account_id: str = "U1", con_id: int = 1, symbol: str = "AAPL",
           commission: float = -1.0, fx: float = 0.9,
           trade_dt: str = "2026-04-24 10:00:00") -> TradeRow:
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
        ib_commission=commission,
        fx_rate_to_base=fx,
        trade_dt=trade_dt,
        buy_sell=BuySell.BUY if qty >= 0 else BuySell.SELL,
        source="flex_tcf",
        source_run_id="run-1",
        ingested_at=time.time(),
        open_close=OpenClose.OPEN,
    )


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "ledger.db"


@pytest.mark.unit
def test_open_db_initialises_schema(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        assert version == ledger_store.SCHEMA_VERSION
        # Sanity: required tables exist
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        for required in (
            "ledger_trades", "ledger_corporate_actions", "ledger_cash_flows",
            "flex_pulls", "positions_snapshot", "fx_rates_daily",
            "broker_positions_snapshot", "broker_equity_summary",
            "broker_nav_change", "portfolio_mandate",
            "portfolio_mandate_rule", "portfolio_mandate_exception",
            "instruments", "reconciliation_log",
        ):
            assert required in tables


@pytest.mark.unit
def test_insert_trades_is_idempotent(db_path: Path):
    """Same ib_exec_id inserted twice should land once (INSERT OR IGNORE)."""
    with ledger_store.open_db(db_path) as conn:
        first = ledger_store.insert_trades(conn, [_trade("EX-A"), _trade("EX-B")])
        assert first == 2
        second = ledger_store.insert_trades(conn, [_trade("EX-A"), _trade("EX-C")])
        # Only EX-C is new; EX-A is dup-ignored
        assert second == 1
        rows = ledger_store.list_trades(conn, account_id="U1")
        assert {r["ib_exec_id"] for r in rows} == {"EX-A", "EX-B", "EX-C"}


@pytest.mark.unit
def test_make_trade_id_is_deterministic_per_account_and_exec():
    a = ledger_store.make_trade_id("U1", "EX-1")
    b = ledger_store.make_trade_id("U1", "EX-1")
    c = ledger_store.make_trade_id("U2", "EX-1")
    assert a == b
    assert a != c


@pytest.mark.unit
def test_make_cash_flow_id_prefers_native_id():
    native = ledger_store.make_cash_flow_id(
        "U1", "USD", "2026-03-01", 100.0, CashFlowType.DEPOSIT, native_id="TX-1",
    )
    assert native == "U1__TX-1"

    # Without native id, derived from composite — same input -> same id
    a = ledger_store.make_cash_flow_id("U1", "USD", "2026-03-01", 100.0, CashFlowType.DEPOSIT)
    b = ledger_store.make_cash_flow_id("U1", "USD", "2026-03-01", 100.0, CashFlowType.DEPOSIT)
    assert a == b
    # Different amount -> different id
    c = ledger_store.make_cash_flow_id("U1", "USD", "2026-03-01", 200.0, CashFlowType.DEPOSIT)
    assert a != c


@pytest.mark.unit
def test_list_trades_filters_by_account_symbol_and_date(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [
            _trade("EX-1", trade_dt="2026-01-10 09:00:00", symbol="AAPL"),
            _trade("EX-2", trade_dt="2026-02-10 09:00:00", symbol="AAPL"),
            _trade("EX-3", trade_dt="2026-03-10 09:00:00", symbol="MSFT", con_id=2),
        ])
        feb_only = ledger_store.list_trades(
            conn, account_id="U1", from_date="2026-02-01", to_date="2026-02-28",
        )
        assert [r["ib_exec_id"] for r in feb_only] == ["EX-2"]

        msft = ledger_store.list_trades(conn, account_id="U1", symbol="MSFT")
        assert [r["ib_exec_id"] for r in msft] == ["EX-3"]


@pytest.mark.unit
def test_write_pull_result_rolls_back_on_failure(db_path: Path, monkeypatch):
    """If any inner write fails, none of the pull artefacts should land."""
    pull = FlexPullResult(
        run_id="run-1", query_id=1, pulled_at=time.time(),
        period_from="2026-04-24", period_to="2026-04-24",
        xml_path="/tmp/x.xml", xml_sha256="abc",
        trades=[_trade("EX-1")],
        cash_flows=[
            CashFlow(
                account_id="U1", flow_id="U1__F1", currency="EUR",
                amount=100.0, flow_type=CashFlowType.DEPOSIT,
                flow_dt="2026-04-24", source="flex_activity",
                source_run_id="run-1", ingested_at=time.time(),
            ),
        ],
        instruments=[InstrumentInfo(symbol="AAPL", asset_class=AssetClass.STK, con_id=1)],
    )

    # Force insert_corporate_actions to blow up mid-transaction.
    def _boom(*_a, **_k):
        raise RuntimeError("forced failure")
    monkeypatch.setattr(ledger_store, "insert_corporate_actions", _boom)

    with ledger_store.open_db(db_path) as conn:
        with pytest.raises(RuntimeError):
            ledger_store.write_pull_result(conn, pull)
        # Nothing should have landed
        assert ledger_store.list_trades(conn, account_id="U1") == []
        assert conn.execute("SELECT COUNT(*) FROM flex_pulls").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM ledger_cash_flows").fetchone()[0] == 0


@pytest.mark.unit
def test_write_pull_result_persists_all_sections(db_path: Path):
    pull = FlexPullResult(
        run_id="run-2", query_id=2, pulled_at=time.time(),
        period_from="2026-04-24", period_to="2026-04-24",
        xml_path="/tmp/y.xml", xml_sha256="def",
        trades=[_trade("EX-1"), _trade("EX-2")],
        corporate_actions=[
            CorporateAction(
                account_id="U1", con_id=1, symbol="AAPL",
                action_type=CorporateActionType.SPLIT, ex_date="2026-02-01",
                description="4:1 split", source="flex_activity",
                source_run_id="run-2", ingested_at=time.time(),
            ),
        ],
        cash_flows=[
            CashFlow(
                account_id="U1", flow_id="U1__F1", currency="EUR",
                amount=500.0, flow_type=CashFlowType.DEPOSIT,
                flow_dt="2026-03-01", source="flex_activity",
                source_run_id="run-2", ingested_at=time.time(),
            ),
        ],
        fx_rates=[FxRate(date="2026-04-24", currency="USD", base_currency="EUR", rate=0.91)],
        positions=[
            Position(
                account_id="U1",
                con_id=1,
                symbol="AAPL",
                asset_class=AssetClass.STK,
                currency="USD",
                quantity=10,
                cost_price=100,
                cost_basis=1000,
                close_price=120,
                market_value=1200,
                unrealized_pnl=200,
                fx_rate_to_base=0.9,
                level_of_detail="SUMMARY",
                report_date="2026-04-24",
            ),
            Position(
                account_id="U1",
                con_id=1,
                symbol="AAPL",
                asset_class=AssetClass.STK,
                currency="USD",
                quantity=4,
                cost_basis=400,
                market_value=480,
                unrealized_pnl=80,
                fx_rate_to_base=0.9,
                level_of_detail="LOT",
                report_date="2026-04-24",
            ),
        ],
        equity_summaries=[
            EquitySummary(
                account_id="U1",
                currency="EUR",
                report_date="2026-04-24",
                cash=500,
                stock=1080,
                funds=120,
                dividend_accruals=5,
                interest_accruals=2,
                total=1707,
                source_run_id="run-2",
                ingested_at=1.0,
            ),
        ],
        nav_changes=[
            NavChange(
                account_id="U1",
                currency="EUR",
                period_from="2026-01-01",
                period_to="2026-04-24",
                starting_value=1000,
                ending_value=1707,
                twr=10.5,
                deposits_withdrawals=500,
                mtm=180,
                realized=0,
                change_in_unrealized=0,
                dividends=20,
                interest=10,
                withholding_tax=-2,
                commissions=-1,
                transaction_tax=0,
                other_fees=0,
                fx_translation=0,
                change_in_dividend_accruals=0,
                change_in_interest_accruals=0,
                other=0,
                source_run_id="run-2",
                ingested_at=1.0,
                raw_fields={"endingValue": "1707"},
            ),
        ],
        instruments=[InstrumentInfo(symbol="AAPL", asset_class=AssetClass.STK, con_id=1)],
    )

    with ledger_store.open_db(db_path) as conn:
        counts = ledger_store.write_pull_result(conn, pull)
        assert counts["new_trades"] == 2
        assert counts["new_corporate_actions"] == 1
        assert counts["new_cash_flows"] == 1
        assert counts["broker_positions_upserted"] == 1
        assert counts["equity_summaries_upserted"] == 1
        assert counts["nav_changes_upserted"] == 1

        broker = ledger_store.get_broker_positions_snapshot(
            conn,
            account_id="U1",
            as_of_date="2026-04-25",
        )
        assert list(broker) == [1]
        assert broker[1]["quantity"] == 10
        assert broker[1]["market_value_native"] == 1200
        assert broker[1]["unrealized_pnl_native"] == 200
        assert broker[1]["fx_rate_to_base"] == 0.9
        equity = ledger_store.get_broker_equity_summary(
            conn,
            account_id="U1",
            as_of_date="2026-04-25",
        )
        assert equity is not None
        assert equity["report_date"] == "2026-04-24"
        assert equity["cash"] == 500
        assert equity["dividend_accruals"] == 5
        assert equity["interest_accruals"] == 2
        assert equity["total"] == 1707
        nav_changes = ledger_store.list_broker_nav_changes(
            conn,
            account_id="U1",
        )
        assert len(nav_changes) == 1
        assert nav_changes[0]["twr_percent"] == 10.5
        assert nav_changes[0]["raw_fields"]["endingValue"] == "1707"

        # Idempotency: a second write of the same pull should land zero new rows
        # for the append-only tables. ``flex_pulls`` itself is INSERT OR REPLACE
        # by design (latest counts win for the same run_id).
        counts2 = ledger_store.write_pull_result(conn, pull)
        assert counts2["new_trades"] == 0
        assert counts2["new_corporate_actions"] == 0
        assert counts2["new_cash_flows"] == 0


@pytest.mark.unit
def test_initial_mandate_is_active_and_versioned(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        active = ledger_store.get_mandate(conn)
        history = ledger_store.list_mandates(conn)

    assert active is not None
    assert active["version_label"] == "M-2026-08-29-v1"
    assert active["effective_from"] == "2026-08-29"
    assert active["status"] == "active"
    assert active["base_currency"] == "EUR"
    assert len(active["rules"]) == 8
    assert history[0]["mandate_id"] == active["mandate_id"]


@pytest.mark.unit
def test_mandate_draft_activation_supersedes_prior_version(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        original = ledger_store.get_mandate(conn)
        assert original is not None
        draft = ledger_store.create_mandate_draft(
            conn,
            mandate={
                "version_label": "M-2026-09-01-v2",
                "effective_from": "2026-09-01",
                "objective": original["objective"],
                "base_currency": "EUR",
                "benchmark": original["benchmark"],
                "time_horizon": original["time_horizon"],
                "liquidity_needs": original["liquidity_needs"],
                "drawdown_tolerance": original["drawdown_tolerance"],
                "exclusions": original["exclusions"],
            },
            rules=original["rules"],
        )
        assert draft["status"] == "draft"
        activated = ledger_store.activate_mandate(
            conn,
            mandate_id=draft["mandate_id"],
        )
        prior = ledger_store.get_mandate(
            conn,
            mandate_id=original["mandate_id"],
        )

    assert activated["status"] == "active"
    assert prior is not None
    assert prior["status"] == "superseded"


@pytest.mark.unit
def test_broker_snapshot_aggregates_lots_without_summary(db_path: Path):
    positions = [
        Position(
            account_id="U1",
            con_id=7,
            symbol="FUND",
            asset_class=AssetClass.FUND,
            currency="EUR",
            quantity=2,
            cost_basis=20,
            market_value=22,
            unrealized_pnl=2,
            fx_rate_to_base=1,
            level_of_detail="LOT",
            report_date="2026-04-24",
        ),
        Position(
            account_id="U1",
            con_id=7,
            symbol="FUND",
            asset_class=AssetClass.FUND,
            currency="EUR",
            quantity=3,
            cost_basis=30,
            market_value=36,
            unrealized_pnl=6,
            fx_rate_to_base=1,
            level_of_detail="LOT",
            report_date="2026-04-24",
        ),
    ]

    with ledger_store.open_db(db_path) as conn:
        written = ledger_store.upsert_broker_position_snapshots(
            conn,
            positions,
            source_run_id="run-lots",
            ingested_at=1.0,
        )
        broker = ledger_store.get_broker_positions_snapshot(
            conn,
            account_id="U1",
            as_of_date="2026-04-24",
        )

    assert written == 1
    assert broker[7]["quantity"] == 5
    assert broker[7]["cost_basis_native"] == 50
    assert broker[7]["market_value_native"] == 58
    assert broker[7]["unrealized_pnl_native"] == 8


@pytest.mark.unit
def test_v5_migration_backfills_latest_cached_broker_positions(
    db_path: Path,
    tmp_path: Path,
):
    xml_path = tmp_path / "activity.xml"
    xml_path.write_bytes(
        b"""<?xml version="1.0"?>
<FlexQueryResponse>
  <FlexStatements count="1">
    <FlexStatement accountId="U1" fromDate="20260424" toDate="20260424">
      <AccountInformation accountId="U1" currency="EUR"/>
      <EquitySummaryInBase>
        <EquitySummaryByReportDateInBase accountId="U1" currency="EUR"
          reportDate="20260424" cash="500" stock="1080" funds="120"
          dividendAccruals="5" interestAccruals="2" total="1707"/>
      </EquitySummaryInBase>
      <OpenPositions>
        <OpenPosition accountId="U1" conid="1" symbol="AAPL"
          assetCategory="STK" currency="USD" position="10"
          costBasisPrice="100" costBasisMoney="1000" markPrice="120"
          positionValue="1200" fifoPnlUnrealized="200"
          fxRateToBase="0.9" levelOfDetail="SUMMARY"
          reportDate="20260424"/>
      </OpenPositions>
    </FlexStatement>
  </FlexStatements>
</FlexQueryResponse>"""
    )

    with ledger_store.open_db(db_path) as conn:
        conn.execute(
            """
            INSERT INTO flex_pulls (
                run_id, query_id, pulled_at, period_from, period_to,
                xml_path, xml_sha256, position_count, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "run-migration",
                123,
                1.0,
                "20260424",
                "20260424",
                str(xml_path),
                "abc",
                1,
                "ok",
            ),
        )
        conn.execute("DROP TABLE broker_positions_snapshot")
        conn.execute("PRAGMA user_version = 4")

    with ledger_store.open_db(db_path) as conn:
        broker = ledger_store.get_broker_positions_snapshot(
            conn,
            account_id="U1",
            as_of_date="2026-04-25",
        )
        equity = ledger_store.get_broker_equity_summary(
            conn,
            account_id="U1",
            as_of_date="2026-04-25",
        )
        version = conn.execute("PRAGMA user_version").fetchone()[0]

    assert version == ledger_store.SCHEMA_VERSION
    assert broker[1]["report_date"] == "2026-04-24"
    assert broker[1]["market_value_native"] == 1200
    assert broker[1]["unrealized_pnl_native"] == 200
    assert broker[1]["fx_rate_to_base"] == 0.9
    assert equity is not None
    assert equity["report_date"] == "2026-04-24"
    assert equity["total"] == 1707


@pytest.mark.unit
def test_replace_positions_snapshot_truncates_per_key(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        rows1 = [{
            "con_id": 1, "symbol": "AAPL", "asset_class": "STK",
            "currency": "USD", "quantity": 10.0,
            "avg_cost_native": 100.0, "avg_cost_base": 90.0,
            "total_cost_basis_base": 900.0, "lots_json": "[]",
        }]
        ledger_store.replace_positions_snapshot(conn, "2026-04-24", "U1", rows1)
        rows2 = [{
            "con_id": 1, "symbol": "AAPL", "asset_class": "STK",
            "currency": "USD", "quantity": 7.0,
            "avg_cost_native": 100.0, "avg_cost_base": 90.0,
            "total_cost_basis_base": 630.0, "lots_json": "[]",
        }]
        ledger_store.replace_positions_snapshot(conn, "2026-04-24", "U1", rows2)
        cur = conn.execute(
            "SELECT quantity FROM positions_snapshot WHERE as_of_date = ? AND account_id = ?",
            ("2026-04-24", "U1"),
        ).fetchall()
        assert len(cur) == 1
        assert cur[0]["quantity"] == 7.0


@pytest.mark.unit
def test_get_instrument_returns_latest_seen_for_symbol(db_path: Path):
    older = InstrumentInfo(symbol="AAPL", asset_class=AssetClass.STK, con_id=1, isin="OLD")
    newer = InstrumentInfo(symbol="AAPL", asset_class=AssetClass.STK, con_id=1, isin="NEW")
    with ledger_store.open_db(db_path) as conn:
        ledger_store.upsert_instruments(conn, [older], now_ts=1.0)
        ledger_store.upsert_instruments(conn, [newer], now_ts=2.0)
        got = ledger_store.get_instrument(conn, symbol="AAPL")
        assert got is not None
        assert got["isin"] == "NEW"


# ---------- Plan 02-01 readers: positions snapshot + reconciliation + SQ-0 ----------


def _pos_row(
    *,
    con_id: int = 1,
    symbol: str = "AAPL",
    asset_class: str = "STK",
    currency: str = "USD",
    quantity: float = 10.0,
    total_cost_basis_base: float = 1500.0,
) -> dict:
    return {
        "con_id": con_id,
        "symbol": symbol,
        "asset_class": asset_class,
        "currency": currency,
        "listing_exchange": "NASDAQ",
        "isin": None,
        "quantity": quantity,
        "avg_cost_native": 150.0,
        "avg_cost_base": 135.0,
        "total_cost_basis_base": total_cost_basis_base,
        "realized_pnl_ytd_base": 0.0,
        "lots_json": "[]",
    }


def _recon_row(
    *,
    account_id: str = "U1",
    con_id: int = 1,
    symbol: str = "AAPL",
    as_of_date: str = "2026-05-15",
    severity: str = "OK",
    reconciled_at: float | None = None,
    delta: float = 0.0,
) -> dict:
    return {
        "reconciled_at": reconciled_at if reconciled_at is not None else time.time(),
        "as_of_date": as_of_date,
        "account_id": account_id,
        "con_id": con_id,
        "symbol": symbol,
        "ledger_qty": 10.0,
        "ibkr_qty": 10.0,
        "delta": delta,
        "severity": severity,
        "notes": "",
    }


@pytest.mark.unit
def test_get_positions_snapshot_returns_seeded_rows(db_path: Path):
    """Reader returns dicts for (account_id, as_of_date), ordered by cost basis desc."""
    with ledger_store.open_db(db_path) as conn:
        ledger_store.replace_positions_snapshot(
            conn, "2026-05-15", "U1",
            [
                _pos_row(con_id=1, symbol="AAPL", total_cost_basis_base=500.0),
                _pos_row(con_id=2, symbol="MSFT", total_cost_basis_base=1500.0),
            ],
        )
        # A different (account_id, as_of_date) should be invisible.
        ledger_store.replace_positions_snapshot(
            conn, "2026-05-14", "U1", [_pos_row(con_id=3, symbol="GOOG")],
        )

        got = ledger_store.get_positions_snapshot(
            conn, account_id="U1", as_of_date="2026-05-15",
        )
        assert [r["symbol"] for r in got] == ["MSFT", "AAPL"]
        assert all(isinstance(r, dict) for r in got)
        assert got[0]["total_cost_basis_base"] == 1500.0


@pytest.mark.unit
def test_get_latest_reconciliation_dedup_by_conid_keeps_newest(db_path: Path):
    """Two recon rows for same con_id → only the newest reconciled_at wins."""
    with ledger_store.open_db(db_path) as conn:
        ledger_store.write_reconciliation(conn, [
            _recon_row(con_id=1, severity="BLOCKER", reconciled_at=1000.0),
            _recon_row(con_id=1, severity="OK", reconciled_at=2000.0),  # newer wins
            _recon_row(con_id=2, severity="OK", reconciled_at=1500.0, symbol="MSFT"),
        ])
        got = ledger_store.get_latest_reconciliation(
            conn, account_id="U1", as_of_date="2026-05-15",
        )
        by_conid = {r["con_id"]: r for r in got}
        assert set(by_conid.keys()) == {1, 2}
        assert by_conid[1]["severity"] == "OK"
        assert by_conid[2]["severity"] == "OK"

        # Empty when nothing matches
        empty = ledger_store.get_latest_reconciliation(
            conn, account_id="U1", as_of_date="2026-04-01",
        )
        assert empty == []


@pytest.mark.unit
def test_get_zero_trade_conids_excludes_traded_conids(db_path: Path):
    """SQ-0 anti-join: positions with at least one matching trade row are NOT in the set."""
    with ledger_store.open_db(db_path) as conn:
        ledger_store.replace_positions_snapshot(
            conn, "2026-05-15", "U1",
            [
                _pos_row(con_id=1, symbol="AAPL"),       # has trade → excluded
                _pos_row(con_id=2, symbol="MSFT"),       # no trade → SQ-0
                _pos_row(con_id=3, symbol="GOOG"),       # no trade → SQ-0
            ],
        )
        ledger_store.insert_trades(conn, [_trade("EX-AAPL", con_id=1, symbol="AAPL")])

        sq0 = ledger_store.get_zero_trade_conids(
            conn, account_id="U1", as_of_date="2026-05-15",
        )
        assert sq0 == {2, 3}
