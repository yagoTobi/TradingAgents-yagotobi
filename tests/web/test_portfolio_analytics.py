from __future__ import annotations

import math

from web.backend.portfolio_analytics import (
    _attribution,
    calculate_performance,
    select_performance_flows,
)


def test_calculate_performance_adjusts_for_external_flows():
    nav = [
        {"report_date": "2026-01-01", "total": 100.0},
        {"report_date": "2026-01-02", "total": 120.0},
        {"report_date": "2026-01-03", "total": 132.0},
    ]
    flows = [
        {
            "flow_dt": "2026-01-02",
            "flow_type": "DEPOSIT",
            "currency": "EUR",
            "amount": 10.0,
            "fx_rate_to_base": None,
        }
    ]

    result = calculate_performance(nav, flows)

    assert result["available"] is True
    assert result["opening_nav"] == 100
    assert result["ending_nav"] == 132
    assert result["net_external_contributions"] == 10
    assert result["net_investment_result"] == 22
    assert math.isclose(result["twr"], 0.20, rel_tol=1e-9)
    assert result["max_drawdown"] == 0
    # A two-day 21% result has an annualized rate outside the guarded solver
    # bracket, so XIRR is intentionally unavailable rather than misleading.
    assert result["xirr"] is None


def test_calculate_performance_produces_xirr_for_realistic_horizon():
    result = calculate_performance(
        [
            {"report_date": "2025-01-01", "total": 100.0},
            {"report_date": "2026-01-01", "total": 110.0},
        ],
        [],
    )

    assert result["xirr"] is not None
    assert math.isclose(result["xirr"], 0.10, rel_tol=1e-6)


def test_calculate_performance_flags_missing_non_eur_fx():
    nav = [
        {"report_date": "2026-01-01", "total": 100.0},
        {"report_date": "2026-01-02", "total": 110.0},
    ]
    flows = [
        {
            "flow_dt": "2026-01-02",
            "flow_type": "DEPOSIT",
            "currency": "USD",
            "amount": 10.0,
            "fx_rate_to_base": None,
        }
    ]

    result = calculate_performance(nav, flows)

    assert result["issues"][0]["code"] == "missing-flow-fx"


def test_official_periods_prefer_flex_flows_over_csv_bootstrap_duplicates():
    flows = [
        {"source": "activity_statement_csv", "amount": 700_000},
        {"source": "flex_activity", "amount": 700_000},
        {"source": "flex_activity", "amount": 2_000_000},
        {"source": "flex_activity", "amount": 2_000_000},
        {"source": "flex_activity", "amount": 2_000_000},
    ]

    selected = select_performance_flows(flows, [{"period_from": "2025-01-01"}])

    assert len(selected) == 4
    assert all(flow["source"] == "flex_activity" for flow in selected)


def test_attribution_sums_selected_official_periods():
    result = _attribution(
        [
            {"mtm": 100, "dividends": 10, "commissions": -2},
            {"mtm": 50, "dividends": 5, "commissions": -1},
        ]
    )

    values = {item["label"]: item["value"] for item in result}
    assert values["Market movement"] == 150
    assert values["Dividends"] == 15
    assert values["Commissions"] == -3


def test_analytics_endpoint_returns_empty_quality_state(client, monkeypatch, tmp_path):
    monkeypatch.setenv("TRADINGAGENTS_LEDGER_DB_PATH", str(tmp_path / "ledger.db"))

    response = client.get("/api/portfolio/analytics?account_id=U-TEST")

    assert response.status_code == 200
    payload = response.json()
    assert payload["account_id"] == "U-TEST"
    assert payload["performance"]["available"] is False
    assert payload["mandate"]["effective_from"] == "2026-08-29"
    assert payload["data_quality"]["issues"][0]["code"] == "no-nav-history"
    assert payload["backcast"]["available"] is False


def test_mandate_draft_and_activation_endpoints(client, monkeypatch, tmp_path):
    monkeypatch.setenv("TRADINGAGENTS_LEDGER_DB_PATH", str(tmp_path / "ledger.db"))
    active = client.get("/api/portfolio/analytics/mandates").json()["mandates"][0]
    body = {
        "version_label": "M-2026-09-01-v2",
        "effective_from": "2026-09-01",
        "objective": active["objective"],
        "base_currency": active["base_currency"],
        "benchmark": active["benchmark"],
        "time_horizon": active["time_horizon"],
        "liquidity_needs": active["liquidity_needs"],
        "drawdown_tolerance": active["drawdown_tolerance"],
        "exclusions": active["exclusions"],
        "rules": active["rules"],
    }
    draft_response = client.post("/api/portfolio/analytics/mandates", json=body)

    assert draft_response.status_code == 201
    draft = draft_response.json()
    assert draft["status"] == "draft"

    activation = client.post(
        f"/api/portfolio/analytics/mandates/{draft['mandate_id']}/activate"
    )
    assert activation.status_code == 200
    assert activation.json()["status"] == "active"
