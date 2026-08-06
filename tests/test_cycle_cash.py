"""Tests for cash-by-currency aggregation over ledger_cash_flows (A4 closure).

Two layers:
  * pure aggregate_cash_by_currency logic, driven by explicit seeded dict rows —
    inclusion/exclusion asserted by flow_type NAME, and the null-FX policy
    (same-currency -> 1.0, foreign -> degraded, never silently summed);
  * the ledger readers + build_cycle_context wiring, driven by a seeded tmp_path
    ledger.db (never the real DB).
"""
from __future__ import annotations

import time
from pathlib import Path

import pytest

from tradingagents.cycle.cash import (
    EXCLUDED_CASH_FLOW_TYPES,
    INCLUDED_CASH_FLOW_TYPES,
    aggregate_cash_by_currency,
    cash_from_report_snapshot,
)
from tradingagents.dataflows.ibkr.models import (
    AssetClass,
    BuySell,
    CashFlow,
    CashFlowType,
    CashReportEntry,
    OpenClose,
    TradeRow,
)
from tradingagents.storage import ledger_store


# ---------- helpers ----------


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "ledger.db"


def _row(currency: str, amount: float, flow_type: str, fx: float | None) -> dict:
    """A ledger_cash_flows row in the shape get_cash_flows returns."""
    return {
        "currency": currency,
        "amount": amount,
        "flow_type": flow_type,
        "fx_rate_to_base": fx,
    }


def _cashflow(
    flow_id: str,
    *,
    account_id: str = "U1",
    currency: str = "EUR",
    amount: float = 100.0,
    flow_type: CashFlowType = CashFlowType.DEPOSIT,
    flow_dt: str = "2026-05-10",
    fx: float | None = 1.0,
) -> CashFlow:
    return CashFlow(
        account_id=account_id,
        flow_id=flow_id,
        currency=currency,
        amount=amount,
        flow_type=flow_type,
        flow_dt=flow_dt,
        source="flex_activity",
        source_run_id="run-1",
        ingested_at=time.time(),
        description=None,
        fx_rate_to_base=fx,
    )


def _trade(ib_exec_id: str = "EX-1", *, account_id: str = "U1", base_currency: str = "EUR") -> TradeRow:
    return TradeRow(
        account_id=account_id,
        ib_exec_id=ib_exec_id,
        con_id=1,
        symbol="AAPL",
        asset_class=AssetClass.STK,
        currency="USD",
        base_currency=base_currency,
        quantity_signed=10.0,
        trade_price=100.0,
        proceeds=-1000.0,
        ib_commission=-1.0,
        fx_rate_to_base=0.9,
        trade_dt="2026-04-24 10:00:00",
        buy_sell=BuySell.BUY,
        source="flex_tcf",
        source_run_id="run-1",
        ingested_at=time.time(),
        open_close=OpenClose.OPEN,
    )


# ---------- pure aggregation: per-currency totals ----------


@pytest.mark.unit
def test_per_currency_totals_from_seeded_flows():
    flows = [
        _row("EUR", 1000.0, "DEPOSIT", 1.0),
        _row("EUR", 50.0, "DIVIDEND", 1.0),
        _row("USD", 200.0, "DIVIDEND", 0.9),
        _row("USD", 100.0, "INTEREST_RECEIVED", 0.9),
    ]
    agg = aggregate_cash_by_currency(flows, base_currency="EUR")

    assert agg.by_currency == {"EUR": 1050.0, "USD": 300.0}
    assert agg.total_base == pytest.approx(1050.0 + 270.0)  # 200*0.9 + 100*0.9 = 270
    assert agg.base_currency == "EUR"
    assert agg.degraded is False
    assert agg.degraded_currencies == ()


@pytest.mark.unit
def test_signed_debits_reduce_native_balance():
    """IBKR amounts are pre-signed: FEE / WITHHOLDING_TAX are negative and net down."""
    flows = [
        _row("EUR", 1000.0, "DEPOSIT", 1.0),
        _row("EUR", -40.0, "FEE", 1.0),
        _row("EUR", -60.0, "WITHHOLDING_TAX", 1.0),
    ]
    agg = aggregate_cash_by_currency(flows, base_currency="EUR")
    assert agg.by_currency == {"EUR": 900.0}
    assert agg.total_base == pytest.approx(900.0)


# ---------- pure aggregation: inclusion / exclusion by flow_type NAME ----------


@pytest.mark.unit
@pytest.mark.parametrize("flow_type", sorted(INCLUDED_CASH_FLOW_TYPES))
def test_each_included_flow_type_contributes_by_name(flow_type: str):
    agg = aggregate_cash_by_currency(
        [_row("EUR", 10.0, flow_type, 1.0)], base_currency="EUR",
    )
    assert agg.by_currency == {"EUR": 10.0}, f"{flow_type} should be included"
    assert agg.total_base == pytest.approx(10.0)


@pytest.mark.unit
@pytest.mark.parametrize("flow_type", sorted(EXCLUDED_CASH_FLOW_TYPES))
def test_each_excluded_flow_type_is_dropped_by_name(flow_type: str):
    agg = aggregate_cash_by_currency(
        [_row("EUR", 999.0, flow_type, 1.0)], base_currency="EUR",
    )
    assert agg.by_currency == {}, f"{flow_type} should be excluded"
    assert agg.total_base == 0.0


@pytest.mark.unit
def test_excluded_type_does_not_pollute_included_total():
    """A DEPOSIT lands; a co-located OTHER of 999 must NOT be summed in."""
    flows = [
        _row("EUR", 100.0, "DEPOSIT", 1.0),
        _row("EUR", 999.0, "OTHER", 1.0),
    ]
    agg = aggregate_cash_by_currency(flows, base_currency="EUR")
    assert agg.by_currency == {"EUR": 100.0}
    assert agg.total_base == pytest.approx(100.0)


@pytest.mark.unit
def test_included_and_excluded_sets_partition_the_enum():
    """Every CashFlowType is classified exactly once — guards future enum additions."""
    all_types = {t.value for t in CashFlowType}
    assert INCLUDED_CASH_FLOW_TYPES.isdisjoint(EXCLUDED_CASH_FLOW_TYPES)
    assert INCLUDED_CASH_FLOW_TYPES | EXCLUDED_CASH_FLOW_TYPES == all_types


# ---------- pure aggregation: null-FX policy ----------


@pytest.mark.unit
def test_same_currency_null_fx_treated_as_one():
    flows = [_row("EUR", 500.0, "DEPOSIT", None)]
    agg = aggregate_cash_by_currency(flows, base_currency="EUR")

    assert agg.by_currency == {"EUR": 500.0}
    assert agg.total_base == pytest.approx(500.0)  # null rate == 1.0 for base ccy
    assert agg.degraded is False
    assert agg.degraded_currencies == ()


@pytest.mark.unit
def test_foreign_currency_null_fx_flagged_degraded_not_summed():
    flows = [
        _row("EUR", 100.0, "DEPOSIT", None),   # base ccy, null -> 1.0
        _row("USD", 50.0, "DIVIDEND", None),   # foreign + null -> unconvertible
    ]
    agg = aggregate_cash_by_currency(flows, base_currency="EUR")

    assert agg.by_currency == {"EUR": 100.0, "USD": 50.0}  # native still complete
    assert agg.total_base == pytest.approx(100.0)          # USD NOT silently summed
    assert agg.degraded is True
    assert agg.degraded_currencies == ("USD",)


@pytest.mark.unit
def test_foreign_currency_with_fx_converts_to_base():
    flows = [_row("USD", 100.0, "DIVIDEND", 0.85)]
    agg = aggregate_cash_by_currency(flows, base_currency="EUR")

    assert agg.by_currency == {"USD": 100.0}
    assert agg.total_base == pytest.approx(85.0)
    assert agg.degraded is False


@pytest.mark.unit
def test_foreign_currency_partial_fx_sums_convertible_and_flags_degraded():
    """One USD flow has FX, another is null: convertible one counts, currency still degraded."""
    flows = [
        _row("USD", 100.0, "DIVIDEND", 0.9),   # convertible
        _row("USD", 40.0, "INTEREST_RECEIVED", None),  # unconvertible
    ]
    agg = aggregate_cash_by_currency(flows, base_currency="EUR")

    assert agg.by_currency == {"USD": 140.0}          # native complete
    assert agg.total_base == pytest.approx(90.0)       # only the 100*0.9 convertible leg
    assert agg.degraded is True
    assert agg.degraded_currencies == ("USD",)


@pytest.mark.unit
def test_none_base_currency_marks_all_currencies_degraded():
    """No resolvable base ccy: native totals survive; nothing converts; all degraded."""
    flows = [
        _row("EUR", 100.0, "DEPOSIT", None),
        _row("USD", 50.0, "DIVIDEND", 0.9),
    ]
    agg = aggregate_cash_by_currency(flows, base_currency=None)

    assert agg.by_currency == {"EUR": 100.0, "USD": 50.0}
    assert agg.total_base == 0.0
    assert agg.degraded is True
    assert agg.degraded_currencies == ("EUR", "USD")


@pytest.mark.unit
def test_empty_flows_is_clean_not_degraded():
    agg = aggregate_cash_by_currency([], base_currency="EUR")
    assert agg.by_currency == {}
    assert agg.total_base == 0.0
    assert agg.degraded is False
    assert agg.degraded_currencies == ()


# ---------- ledger readers ----------


@pytest.mark.unit
def test_get_cash_flows_cumulative_bound_uses_date_prefix(db_path: Path):
    """as_of_date bound is cumulative and compares the 10-char date prefix only.

    A same-day 'YYYY-MM-DD HH:MM:SS' row must be kept (its prefix == as_of_date),
    while the next calendar day is dropped.
    """
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_cash_flows(conn, [
            _cashflow("F1", flow_dt="2026-05-14", amount=10.0),
            _cashflow("F2", flow_dt="2026-05-15 20:20:00", amount=20.0),
            _cashflow("F3", flow_dt="2026-05-16", amount=30.0),
        ])

        bounded = ledger_store.get_cash_flows(
            conn, account_id="U1", as_of_date="2026-05-15",
        )
        assert {r["flow_id"] for r in bounded} == {"F1", "F2"}

        all_rows = ledger_store.get_cash_flows(conn, account_id="U1")
        assert {r["flow_id"] for r in all_rows} == {"F1", "F2", "F3"}


@pytest.mark.unit
def test_get_cash_flows_scopes_to_account(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_cash_flows(conn, [
            _cashflow("F1", account_id="U1"),
            _cashflow("F2", account_id="U2"),
        ])
        got = ledger_store.get_cash_flows(conn, account_id="U1")
        assert {r["flow_id"] for r in got} == {"F1"}


@pytest.mark.unit
def test_get_base_currency_derived_from_trades(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [_trade(account_id="U1", base_currency="EUR")])
        assert ledger_store.get_base_currency(conn, account_id="U1") == "EUR"


@pytest.mark.unit
def test_get_base_currency_falls_back_to_fx_rates(db_path: Path):
    from tradingagents.dataflows.ibkr.models import FxRate

    with ledger_store.open_db(db_path) as conn:
        ledger_store.upsert_fx_rates(conn, [
            FxRate(date="2026-05-15", currency="USD", base_currency="EUR", rate=0.9),
        ])
        assert ledger_store.get_base_currency(conn, account_id="U1") == "EUR"


@pytest.mark.unit
def test_get_base_currency_none_when_ledger_empty(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        assert ledger_store.get_base_currency(conn, account_id="U1") is None


# ---------- build_cycle_context wiring ----------


@pytest.mark.unit
def test_build_cycle_context_populates_cash_from_ledger(db_path: Path, monkeypatch):
    """End-to-end: seeded ledger cash flows surface on portfolio.cash_* fields,
    with a foreign-currency null-FX flow flagged degraded (not summed to base)."""
    from tradingagents.cycle.context import build_cycle_context

    monkeypatch.setattr(ledger_store, "_default_db_path", lambda: db_path)

    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [_trade(account_id="U1", base_currency="EUR")])
        ledger_store.insert_cash_flows(conn, [
            _cashflow("F1", currency="EUR", amount=1000.0,
                      flow_type=CashFlowType.DEPOSIT, fx=1.0, flow_dt="2026-05-01"),
            _cashflow("F2", currency="EUR", amount=50.0,
                      flow_type=CashFlowType.DIVIDEND, fx=None, flow_dt="2026-05-02"),
            _cashflow("F3", currency="USD", amount=200.0,
                      flow_type=CashFlowType.DIVIDEND, fx=None, flow_dt="2026-05-03"),
            _cashflow("F4", currency="EUR", amount=999.0,
                      flow_type=CashFlowType.OTHER, fx=1.0, flow_dt="2026-05-04"),
        ])

    ctx = build_cycle_context(as_of_date="2026-05-15", account_id="U1")
    p = ctx.portfolio

    assert p.cash_by_ccy == {"EUR": 1050.0, "USD": 200.0}
    assert p.cash_base_currency == "EUR"
    assert p.cash_total_base == pytest.approx(1050.0)
    assert p.cash_degraded is True
    assert p.cash_degraded_currencies == ("USD",)


@pytest.mark.unit
def test_build_cycle_context_no_cash_flows_is_clean(db_path: Path, monkeypatch):
    from tradingagents.cycle.context import build_cycle_context

    monkeypatch.setattr(ledger_store, "_default_db_path", lambda: db_path)
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [_trade(account_id="U1", base_currency="EUR")])

    ctx = build_cycle_context(as_of_date="2026-05-15", account_id="U1")
    p = ctx.portfolio

    assert p.cash_by_ccy == {}
    assert p.cash_total_base == 0.0
    assert p.cash_degraded is False
    assert p.cash_degraded_currencies == ()


# ---------- CashReport snapshot helpers ----------

# Real verified endingCash from account U12126276 as of 2026-08-05 (task evidence).
REAL_EUR = 1362803.900049434
REAL_USD = 17484.360485
REAL_BASE = 1377937.313423621


def _report_row(currency: str, ending_cash: float, level: str = "Currency") -> dict:
    """A cash_report_snapshot row in the shape get_cash_report_snapshot returns."""
    return {"currency": currency, "ending_cash": ending_cash, "level_of_detail": level}


def _report_entry(
    currency: str,
    ending_cash: float,
    *,
    account_id: str = "U1",
    as_of_date: str = "2026-08-05",
    level: str = "Currency",
    run_id: str = "run-1",
) -> CashReportEntry:
    return CashReportEntry(
        account_id=account_id,
        currency=currency,
        ending_cash=ending_cash,
        as_of_date=as_of_date,
        source="flex_activity",
        source_run_id=run_id,
        ingested_at=time.time(),
        level_of_detail=level,
    )


# ---------- CashReport snapshot: authoritative aggregation ----------


@pytest.mark.unit
def test_report_uses_base_summary_as_authoritative_total():
    rows = [
        _report_row("BASE_SUMMARY", REAL_BASE, level="BaseCurrency"),
        _report_row("EUR", REAL_EUR),
        _report_row("USD", REAL_USD),
    ]
    agg = cash_from_report_snapshot(rows, base_currency="EUR")

    assert agg.by_currency == {
        "EUR": pytest.approx(REAL_EUR),
        "USD": pytest.approx(REAL_USD),
    }
    assert agg.total_base == pytest.approx(REAL_BASE)
    assert agg.base_currency == "EUR"
    assert agg.degraded is False
    assert agg.degraded_currencies == ()


@pytest.mark.unit
def test_report_excludes_base_summary_from_by_currency():
    rows = [
        _report_row("BASE_SUMMARY", 1000.0, level="BaseCurrency"),
        _report_row("EUR", 900.0),
    ]
    agg = cash_from_report_snapshot(rows, base_currency="EUR")

    assert "BASE_SUMMARY" not in agg.by_currency
    assert agg.by_currency == {"EUR": 900.0}
    assert agg.total_base == pytest.approx(1000.0)


@pytest.mark.unit
def test_report_single_base_currency_no_summary_not_degraded():
    agg = cash_from_report_snapshot([_report_row("EUR", 900.0)], base_currency="EUR")

    assert agg.by_currency == {"EUR": 900.0}
    assert agg.total_base == pytest.approx(900.0)
    assert agg.degraded is False
    assert agg.degraded_currencies == ()


@pytest.mark.unit
def test_report_no_summary_multi_currency_degrades_foreign():
    """No BASE_SUMMARY row: only the base-ccy native is a trustworthy base total;
    foreign natives are unconvertible here, so they surface as degraded."""
    rows = [_report_row("EUR", 900.0), _report_row("USD", 50.0)]
    agg = cash_from_report_snapshot(rows, base_currency="EUR")

    assert agg.by_currency == {"EUR": 900.0, "USD": 50.0}
    assert agg.total_base == pytest.approx(900.0)
    assert agg.degraded is True
    assert agg.degraded_currencies == ("USD",)


@pytest.mark.unit
def test_report_no_summary_none_base_all_degraded():
    rows = [_report_row("EUR", 900.0), _report_row("USD", 50.0)]
    agg = cash_from_report_snapshot(rows, base_currency=None)

    assert agg.by_currency == {"EUR": 900.0, "USD": 50.0}
    assert agg.total_base == 0.0
    assert agg.degraded is True
    assert agg.degraded_currencies == ("EUR", "USD")


@pytest.mark.unit
def test_report_empty_is_clean_not_degraded():
    agg = cash_from_report_snapshot([], base_currency="EUR")

    assert agg.by_currency == {}
    assert agg.total_base == 0.0
    assert agg.degraded is False
    assert agg.degraded_currencies == ()


# ---------- cash_report_snapshot store: upsert-on-repull + reader ----------


@pytest.mark.unit
def test_cash_report_upsert_on_repull_overwrites_not_duplicates(db_path: Path):
    """Re-pull for the same (as_of_date, account_id, currency) UPDATES in place:
    row count is fixed and the latest endingCash + provenance win."""
    with ledger_store.open_db(db_path) as conn:
        ledger_store.upsert_cash_report_snapshots(conn, [
            _report_entry("BASE_SUMMARY", 1043.0, level="BaseCurrency", run_id="run-1"),
            _report_entry("EUR", 1000.0, run_id="run-1"),
            _report_entry("USD", 50.0, run_id="run-1"),
        ])
        ledger_store.upsert_cash_report_snapshots(conn, [
            _report_entry("BASE_SUMMARY", 1160.0, level="BaseCurrency", run_id="run-2"),
            _report_entry("EUR", 1111.0, run_id="run-2"),
            _report_entry("USD", 55.0, run_id="run-2"),
        ])
        rows = ledger_store.get_cash_report_snapshot(
            conn, account_id="U1", as_of_date="2026-08-05",
        )
        total = conn.execute("SELECT COUNT(*) FROM cash_report_snapshot").fetchone()[0]

    assert total == 3
    by = {r["currency"]: r for r in rows}
    assert by["EUR"]["ending_cash"] == 1111.0
    assert by["USD"]["ending_cash"] == 55.0
    assert by["BASE_SUMMARY"]["ending_cash"] == 1160.0
    assert by["EUR"]["source_run_id"] == "run-2"


@pytest.mark.unit
def test_get_cash_report_snapshot_picks_latest_on_or_before(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        ledger_store.upsert_cash_report_snapshots(conn, [
            _report_entry("EUR", 100.0, as_of_date="2026-08-04"),
            _report_entry("EUR", 200.0, as_of_date="2026-08-05"),
            _report_entry("EUR", 300.0, as_of_date="2026-08-07"),
        ])
        rows = ledger_store.get_cash_report_snapshot(
            conn, account_id="U1", as_of_date="2026-08-06",
        )
    assert len(rows) == 1
    assert rows[0]["as_of_date"] == "2026-08-05"
    assert rows[0]["ending_cash"] == 200.0


@pytest.mark.unit
def test_get_cash_report_snapshot_scopes_to_account(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        ledger_store.upsert_cash_report_snapshots(conn, [
            _report_entry("EUR", 100.0, account_id="U1"),
            _report_entry("EUR", 999.0, account_id="U2"),
        ])
        rows = ledger_store.get_cash_report_snapshot(conn, account_id="U1")
    assert len(rows) == 1
    assert rows[0]["ending_cash"] == 100.0


@pytest.mark.unit
def test_get_cash_report_snapshot_empty_when_none(db_path: Path):
    with ledger_store.open_db(db_path) as conn:
        assert ledger_store.get_cash_report_snapshot(conn, account_id="U1") == []


# ---------- build_cycle_context: CashReport snapshot is authoritative ----------


@pytest.mark.unit
def test_build_cycle_context_cash_from_report_snapshot(db_path: Path, monkeypatch):
    """cash_* come from IBKR's CashReport endingCash and WIN over a (misleading)
    ledger_cash_flows reconstruction seeded alongside it."""
    from tradingagents.cycle.context import build_cycle_context

    monkeypatch.setattr(ledger_store, "_default_db_path", lambda: db_path)
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [_trade(account_id="U1", base_currency="EUR")])
        ledger_store.upsert_cash_report_snapshots(conn, [
            _report_entry("BASE_SUMMARY", 1377937.31, level="BaseCurrency"),
            _report_entry("EUR", 1362803.90),
            _report_entry("USD", 17484.36),
        ])
        ledger_store.insert_cash_flows(conn, [
            _cashflow("F1", currency="EUR", amount=9_999_999.0,
                      flow_type=CashFlowType.DEPOSIT, fx=1.0, flow_dt="2026-08-01"),
        ])

    ctx = build_cycle_context(as_of_date="2026-08-05", account_id="U1")
    p = ctx.portfolio

    assert p.cash_by_ccy == {
        "EUR": pytest.approx(1362803.90),
        "USD": pytest.approx(17484.36),
    }
    assert p.cash_total_base == pytest.approx(1377937.31)  # NOT the 9_999_999 flow
    assert p.cash_base_currency == "EUR"
    assert p.cash_degraded is False
    assert p.cash_degraded_currencies == ()


@pytest.mark.unit
def test_build_cycle_context_falls_back_when_no_report_snapshot(db_path: Path, monkeypatch):
    """No CashReport snapshot yet (e.g. a TCF-only pull): degrade gracefully to
    the documented ledger_cash_flows reconstruction, not report cash-free."""
    from tradingagents.cycle.context import build_cycle_context

    monkeypatch.setattr(ledger_store, "_default_db_path", lambda: db_path)
    with ledger_store.open_db(db_path) as conn:
        ledger_store.insert_trades(conn, [_trade(account_id="U1", base_currency="EUR")])
        ledger_store.insert_cash_flows(conn, [
            _cashflow("F1", currency="EUR", amount=1000.0,
                      flow_type=CashFlowType.DEPOSIT, fx=1.0, flow_dt="2026-08-01"),
        ])

    ctx = build_cycle_context(as_of_date="2026-08-05", account_id="U1")
    p = ctx.portfolio

    assert p.cash_by_ccy == {"EUR": 1000.0}
    assert p.cash_total_base == pytest.approx(1000.0)
    assert p.cash_base_currency == "EUR"
