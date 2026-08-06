"""Behaviour tests for cli/runner.py pure orchestration helpers.

Only the side-effect-free helpers are exercised: config assembly, chunk-message
ingestion, and the research/risk debate-state processors. The graph streaming
loop and interactive prompts in ``run_analysis`` are never driven, and
``TradingAgentsGraph`` is never instantiated.
"""

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from cli.buffer import MessageBuffer
from cli.runner import (
    _build_config,
    _ingest_chunk_messages,
    _process_research_debate,
    _process_risk_debate,
)

pytestmark = pytest.mark.unit


def _selections(**overrides):
    base = {
        "research_depth": 3,
        "shallow_thinker": "quick-model",
        "deep_thinker": "deep-model",
        "backend_url": "http://localhost:1234/v1",
        "llm_provider": "OpenAI",
        "google_thinking_level": "high",
        "openai_reasoning_effort": "medium",
        "anthropic_effort": None,
        "output_language": "Spanish",
    }
    base.update(overrides)
    return base


def test_build_config_maps_selections_and_lowercases_provider():
    config = _build_config(_selections(), checkpoint=True)

    assert config["max_debate_rounds"] == 3
    assert config["max_risk_discuss_rounds"] == 3
    assert config["quick_think_llm"] == "quick-model"
    assert config["deep_think_llm"] == "deep-model"
    assert config["backend_url"] == "http://localhost:1234/v1"
    assert config["llm_provider"] == "openai"
    assert config["google_thinking_level"] == "high"
    assert config["output_language"] == "Spanish"
    assert config["checkpoint_enabled"] is True


def test_build_config_defaults_output_language_and_checkpoint():
    selections = _selections()
    del selections["output_language"]

    config = _build_config(selections, checkpoint=False)

    assert config["output_language"] == "English"
    assert config["checkpoint_enabled"] is False


def test_ingest_chunk_messages_records_messages_and_tool_calls():
    buffer = MessageBuffer()
    buffer.init_for_analysis(["market"])

    chunk = {
        "messages": [
            HumanMessage(content="analyze AAPL", id="m1"),
            AIMessage(
                content="reasoning",
                id="m2",
                tool_calls=[
                    {"name": "get_news", "args": {"ticker": "AAPL"}, "id": "t1", "type": "tool_call"}
                ],
            ),
        ]
    }
    _ingest_chunk_messages(buffer, chunk)

    contents = [c for _, _, c in buffer.messages]
    assert "analyze AAPL" in contents
    assert "reasoning" in contents
    assert any(name == "get_news" for _, name, _ in buffer.tool_calls)


def test_ingest_chunk_messages_dedupes_by_message_id():
    buffer = MessageBuffer()
    buffer.init_for_analysis(["market"])
    chunk = {"messages": [HumanMessage(content="hello", id="dup")]}

    _ingest_chunk_messages(buffer, chunk)
    _ingest_chunk_messages(buffer, chunk)  # same id -> ignored second time

    assert len(buffer.messages) == 1


def test_process_research_debate_progresses_then_completes():
    buffer = MessageBuffer()
    buffer.init_for_analysis(["market"])

    # Bull + bear present, no judge yet -> research team in progress.
    _process_research_debate(
        buffer, {"bull_history": "BULL", "bear_history": "BEAR", "judge_decision": ""}
    )
    assert buffer.agent_status["Bull Researcher"] == "in_progress"
    assert "Bear Researcher Analysis" in buffer.report_sections["investment_plan"]

    # Judge arrives -> research completed, trader kicked off.
    _process_research_debate(
        buffer, {"bull_history": "B", "bear_history": "E", "judge_decision": "JUDGE"}
    )
    assert buffer.agent_status["Research Manager"] == "completed"
    assert buffer.agent_status["Trader"] == "in_progress"
    assert "Research Manager Decision" in buffer.report_sections["investment_plan"]


def test_process_risk_debate_finalizes_portfolio_manager():
    buffer = MessageBuffer()
    buffer.init_for_analysis(["market"])

    _process_risk_debate(
        buffer,
        {
            "aggressive_history": "AGG",
            "conservative_history": "CON",
            "neutral_history": "NEU",
            "judge_decision": "PM VERDICT",
        },
    )

    assert buffer.agent_status["Portfolio Manager"] == "completed"
    assert buffer.agent_status["Aggressive Analyst"] == "completed"
    assert "Portfolio Manager Decision" in buffer.report_sections["final_trade_decision"]
