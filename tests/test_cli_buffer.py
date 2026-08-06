"""Behaviour tests for cli/buffer.py MessageBuffer (pure state container).

MessageBuffer sources its roster (analysts, fixed teams, report sections) from
tradingagents.roster after the T7 refactor, so these tests double as a guard
that the buffer wiring to the roster stays intact. No mocks: the buffer does no
I/O and no rendering.
"""

import pytest

from cli.buffer import MessageBuffer

pytestmark = pytest.mark.unit


def _fixed_agents():
    agents = []
    for team_agents in MessageBuffer.FIXED_AGENTS.values():
        agents.extend(team_agents)
    return agents


def test_init_for_analysis_seeds_all_analysts_and_fixed_agents_pending():
    buffer = MessageBuffer()
    buffer.init_for_analysis(["market", "social", "news", "fundamentals"])

    # Every selected analyst display-name is present and pending.
    for display in MessageBuffer.ANALYST_MAPPING.values():
        assert buffer.agent_status[display] == "pending"

    # Every fixed-team agent is present and pending.
    for agent in _fixed_agents():
        assert buffer.agent_status[agent] == "pending"

    # All seven report sections are tracked (four analyst + three fixed).
    assert set(buffer.report_sections) == set(MessageBuffer.REPORT_SECTIONS)
    assert all(v is None for v in buffer.report_sections.values())


def test_init_for_analysis_is_case_insensitive_and_gates_unselected_sections():
    buffer = MessageBuffer()
    buffer.init_for_analysis(["MARKET"])

    # Case-folded to the canonical key -> Market Analyst tracked.
    assert buffer.agent_status["Market Analyst"] == "pending"
    # Unselected analysts get no status entry.
    assert "Social Analyst" not in buffer.agent_status
    assert "News Analyst" not in buffer.agent_status

    # Only the market analyst section + the three fixed-team sections survive.
    assert set(buffer.report_sections) == {
        "market_report",
        "investment_plan",
        "trader_investment_plan",
        "final_trade_decision",
    }
    # Fixed-team agents are always present regardless of analyst selection.
    assert buffer.agent_status["Portfolio Manager"] == "pending"


def test_update_agent_status_transitions_known_agent_and_tracks_current():
    buffer = MessageBuffer()
    buffer.init_for_analysis(["market"])

    buffer.update_agent_status("Market Analyst", "in_progress")

    assert buffer.agent_status["Market Analyst"] == "in_progress"
    assert buffer.current_agent == "Market Analyst"


def test_update_agent_status_ignores_unknown_agent():
    buffer = MessageBuffer()
    buffer.init_for_analysis(["market"])

    buffer.update_agent_status("Ghost Agent", "completed")

    assert "Ghost Agent" not in buffer.agent_status
    assert buffer.current_agent is None


def test_update_report_section_stores_content_and_builds_reports():
    buffer = MessageBuffer()
    buffer.init_for_analysis(["market"])

    buffer.update_report_section("market_report", "MKT BODY")

    assert buffer.report_sections["market_report"] == "MKT BODY"
    assert "Market Analysis" in buffer.current_report
    assert "MKT BODY" in buffer.current_report
    assert "MKT BODY" in buffer.final_report


def test_update_report_section_ignores_unknown_section():
    buffer = MessageBuffer()
    buffer.init_for_analysis(["market"])

    buffer.update_report_section("does_not_exist", "X")

    assert "does_not_exist" not in buffer.report_sections
    assert buffer.current_report is None


def test_add_message_appends_typed_timestamped_tuple():
    buffer = MessageBuffer()

    buffer.add_message("System", "hello world")

    timestamp, msg_type, content = buffer.messages[-1]
    assert msg_type == "System"
    assert content == "hello world"
    assert isinstance(timestamp, str) and len(timestamp) == 8  # HH:MM:SS


def test_add_tool_call_appends_name_and_args():
    buffer = MessageBuffer()

    buffer.add_tool_call("search_news", {"query": "AAPL"})

    timestamp, name, args = buffer.tool_calls[-1]
    assert name == "search_news"
    assert args == {"query": "AAPL"}
    assert isinstance(timestamp, str)


def test_get_completed_reports_count_requires_content_and_completed_agent():
    buffer = MessageBuffer()
    buffer.init_for_analysis(["market"])
    buffer.update_report_section("market_report", "MKT")

    # Content present but the finalizing agent is still pending -> not counted.
    assert buffer.get_completed_reports_count() == 0

    buffer.update_agent_status("Market Analyst", "completed")
    assert buffer.get_completed_reports_count() == 1
