"""Behaviour tests for cli/messages.py: content extraction, message
classification, tool-arg formatting, and analyst/research status transitions.

These are pure functions over LangChain messages and graph chunks. Real
LangChain message instances are used (classify_message_type dispatches on
isinstance), and a real MessageBuffer drives the status-transition assertions.
"""

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from cli.buffer import MessageBuffer
from cli.messages import (
    classify_message_type,
    extract_content_string,
    format_tool_args,
    update_analyst_statuses,
    update_research_team_status,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("hello ", "hello"),          # plain string is stripped
        ("hello", "hello"),
        ("", None),                    # empty string -> None
        ("   ", None),                 # whitespace-only -> None
        (None, None),                  # None -> None
        ("[]", None),                  # literal empty container -> None
        ("{}", None),                  # literal empty dict -> None
        ({"text": "hi "}, "hi"),       # dict text field, stripped
        ({"text": ""}, None),          # dict empty text -> None
        ({"other": "x"}, None),        # dict without text -> None
        (["a", "b"], "a b"),           # list of strings joined
    ],
)
def test_extract_content_string_variants(raw, expected):
    assert extract_content_string(raw) == expected


def test_extract_content_string_joins_typed_text_blocks():
    content = [
        {"type": "text", "text": "part-one"},
        {"type": "image", "url": "ignored"},
        {"type": "text", "text": "part-two"},
    ]
    assert extract_content_string(content) == "part-one part-two"


def test_classify_human_continue_is_control():
    assert classify_message_type(HumanMessage(content="Continue")) == ("Control", "Continue")


def test_classify_human_other_is_user():
    assert classify_message_type(HumanMessage(content="analyze AAPL")) == ("User", "analyze AAPL")


def test_classify_tool_message_is_data():
    msg = ToolMessage(content="tool output", tool_call_id="call-1")
    assert classify_message_type(msg) == ("Data", "tool output")


def test_classify_ai_message_is_agent():
    assert classify_message_type(AIMessage(content="reasoning")) == ("Agent", "reasoning")


def test_classify_unknown_message_is_system():
    assert classify_message_type(SystemMessage(content="setup")) == ("System", "setup")


def test_format_tool_args_short_is_verbatim():
    assert format_tool_args({"a": 1}) == "{'a': 1}"


def test_format_tool_args_long_is_truncated_with_ellipsis():
    result = format_tool_args("x" * 200, max_length=80)
    assert len(result) == 80
    assert result.endswith("...")


def test_update_research_team_status_sets_every_member():
    buffer = MessageBuffer()
    buffer.init_for_analysis(["market"])

    update_research_team_status(buffer, "completed")

    for agent in MessageBuffer.FIXED_AGENTS["Research Team"]:
        assert buffer.agent_status[agent] == "completed"


def test_update_analyst_statuses_marks_reported_completed_and_next_active():
    buffer = MessageBuffer()
    buffer.init_for_analysis(["market", "social"])

    # Market analyst produced a report this chunk; social has not started.
    update_analyst_statuses(buffer, {"market_report": "MKT"})

    assert buffer.agent_status["Market Analyst"] == "completed"
    assert buffer.report_sections["market_report"] == "MKT"
    assert buffer.agent_status["Social Analyst"] == "in_progress"


def test_update_analyst_statuses_hands_off_to_bull_researcher_when_all_done():
    buffer = MessageBuffer()
    buffer.init_for_analysis(["market", "social"])

    update_analyst_statuses(buffer, {"market_report": "MKT", "sentiment_report": "SENT"})

    assert buffer.agent_status["Market Analyst"] == "completed"
    assert buffer.agent_status["Social Analyst"] == "completed"
    # No analyst is active -> the first research-team member is kicked off.
    assert buffer.agent_status["Bull Researcher"] == "in_progress"
