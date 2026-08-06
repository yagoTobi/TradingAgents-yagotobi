"""Behaviour tests for cli/reports.py: on-disk report tree layout, the
card.json projection, and the on-screen complete-report render.

save_report_to_disk writes only under the caller-supplied path (tmp_path here).
Real PortfolioDecision instances are constructed (never patched) so card.json
shape assertions exercise the true schema projection in
tradingagents.agents.schemas.
"""

import json

import pytest

import cli.reports as reports
from tradingagents.agents.schemas import (
    PortfolioDecision,
    PortfolioRating,
    PositionAction,
)

pytestmark = pytest.mark.unit


def _decision():
    return PortfolioDecision(
        rating=PortfolioRating.BUY,
        executive_summary="Enter in two tranches, hard stop below 180.",
        investment_thesis="Fundamentals and momentum both align bullishly.",
        price_target=250.0,
        time_horizon="3-6 months",
        position_action=PositionAction.INITIATE,
    )


def _full_state():
    return {
        "trade_date": "2026-01-15",
        "market_report": "MKT",
        "sentiment_report": "SENT",
        "news_report": "NEWS",
        "fundamentals_report": "FUND",
        "investment_debate_state": {
            "bull_history": "BULL",
            "bear_history": "BEAR",
            "judge_decision": "RM PLAN",
        },
        "trader_investment_plan": "TRADE",
        "risk_debate_state": {
            "aggressive_history": "AGG",
            "conservative_history": "CON",
            "neutral_history": "NEU",
            "judge_decision": "PM DECISION",
        },
        "portfolio_decision": _decision().model_dump(),
    }


def _run_meta():
    return {
        "run_id": "run-123",
        "llm_provider": "openai",
        "deep_think_llm": "gpt-deep",
        "quick_think_llm": "gpt-quick",
        "tokens_total": 4321,
        "cost_usd": 0.42,
        "duration_seconds": 12.5,
    }


def test_save_report_to_disk_writes_full_directory_tree(tmp_path):
    out = reports.save_report_to_disk(_full_state(), "AAPL", tmp_path, run_meta=_run_meta())

    assert out == tmp_path / "complete_report.md"
    assert (tmp_path / "1_analysts" / "market.md").read_text() == "MKT"
    assert (tmp_path / "1_analysts" / "sentiment.md").read_text() == "SENT"
    assert (tmp_path / "1_analysts" / "news.md").read_text() == "NEWS"
    assert (tmp_path / "1_analysts" / "fundamentals.md").read_text() == "FUND"
    assert (tmp_path / "2_research" / "bull.md").read_text() == "BULL"
    assert (tmp_path / "2_research" / "bear.md").read_text() == "BEAR"
    assert (tmp_path / "2_research" / "manager.md").read_text() == "RM PLAN"
    assert (tmp_path / "3_trading" / "trader.md").read_text() == "TRADE"
    assert (tmp_path / "4_risk" / "aggressive.md").read_text() == "AGG"
    assert (tmp_path / "4_risk" / "conservative.md").read_text() == "CON"
    assert (tmp_path / "4_risk" / "neutral.md").read_text() == "NEU"
    assert (tmp_path / "5_portfolio" / "decision.md").read_text() == "PM DECISION"

    complete = out.read_text()
    assert "Trading Analysis Report: AAPL" in complete
    assert "MKT" in complete and "PM DECISION" in complete


def test_save_report_to_disk_projects_expected_card_json(tmp_path):
    reports.save_report_to_disk(_full_state(), "AAPL", tmp_path, run_meta=_run_meta())

    card = json.loads((tmp_path / "5_portfolio" / "card.json").read_text())

    assert card["schema_version"] == "v1"
    assert card["ticker"] == "AAPL"
    assert card["trade_date"] == "2026-01-15"
    assert card["run_id"] == "run-123"
    assert card["rating"] == "Buy"
    assert card["executive_summary"].startswith("Enter in two tranches")
    assert card["investment_thesis"].startswith("Fundamentals")
    assert card["price_target"] == 250.0
    assert card["time_horizon"] == "3-6 months"
    assert card["position_action"] == "initiate"
    assert card["provider"] == "openai"
    assert card["model_deep"] == "gpt-deep"
    assert card["tokens_total"] == 4321
    assert card["final_trade_decision_md"] == ""  # not in state -> empty string


def test_save_report_to_disk_omits_card_when_no_portfolio_decision(tmp_path):
    state = _full_state()
    del state["portfolio_decision"]

    reports.save_report_to_disk(state, "AAPL", tmp_path, run_meta=_run_meta())

    assert (tmp_path / "5_portfolio" / "decision.md").exists()
    assert not (tmp_path / "5_portfolio" / "card.json").exists()


def test_save_report_to_disk_omits_card_on_invalid_decision(tmp_path):
    state = _full_state()
    state["portfolio_decision"] = {"rating": "NotAValidRating"}

    reports.save_report_to_disk(state, "AAPL", tmp_path, run_meta=_run_meta())

    # decision.md still written; the invalid structured payload yields no card.
    assert (tmp_path / "5_portfolio" / "decision.md").exists()
    assert not (tmp_path / "5_portfolio" / "card.json").exists()


def test_save_report_to_disk_partial_state_skips_absent_sections(tmp_path):
    out = reports.save_report_to_disk({"market_report": "MKT"}, "AAPL", tmp_path)

    assert (tmp_path / "1_analysts" / "market.md").read_text() == "MKT"
    assert not (tmp_path / "5_portfolio").exists()
    assert not (tmp_path / "2_research").exists()
    assert "MKT" in out.read_text()


def test_display_complete_report_renders_sections(monkeypatch):
    with reports.console.capture() as cap:
        reports.display_complete_report(_full_state())
    text = cap.get()

    assert "Complete Analysis Report" in text
    assert "Market Analyst" in text
    assert "Portfolio Manager" in text


def test_display_complete_report_empty_state_renders_header_only():
    with reports.console.capture() as cap:
        reports.display_complete_report({})
    text = cap.get()

    assert "Complete Analysis Report" in text
    assert "Analyst Team Reports" not in text
