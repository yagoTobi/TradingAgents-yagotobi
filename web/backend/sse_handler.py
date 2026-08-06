"""SSE callback + chunk-to-event translation.

WebSSECallback: LangChain callback that emits stats events onto the asyncio queue.
translate_chunk_to_events: ports cli/main.py:1056-1153 state machine, returning
  SSE event dicts instead of calling update_display().
"""

from __future__ import annotations

import ast
import datetime
import json
import threading
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import LLMResult

from cli.buffer import (
    ANALYST_AGENT_NAMES,
    ANALYST_ORDER,
    ANALYST_REPORT_MAP,
    MessageBuffer,
)
from cli.stats_handler import _model_from_serialized
from tradingagents.llm_clients.pricing import compute_cost

SECTION_TITLES = {
    "market_report": "Market Analysis",
    "sentiment_report": "Social Sentiment",
    "news_report": "News Analysis",
    "fundamentals_report": "Fundamentals Analysis",
    "investment_plan": "Research Team Decision",
    "trader_investment_plan": "Trading Team Plan",
    "final_trade_decision": "Portfolio Manager Decision",
}

TEAM_MAP = {
    "Market Analyst": "Analyst Team",
    "Social Analyst": "Analyst Team",
    "News Analyst": "Analyst Team",
    "Fundamentals Analyst": "Analyst Team",
    "Bull Researcher": "Research Team",
    "Bear Researcher": "Research Team",
    "Research Manager": "Research Team",
    "Trader": "Trading Team",
    "Aggressive Analyst": "Risk Management",
    "Conservative Analyst": "Risk Management",
    "Neutral Analyst": "Risk Management",
    "Portfolio Manager": "Portfolio Management",
}


def _is_empty(val) -> bool:
    if val is None:
        return True
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return True
        try:
            return not bool(ast.literal_eval(s))
        except (ValueError, SyntaxError):
            return False
    return not bool(val)


def _extract_content_string(content) -> str | None:
    if _is_empty(content):
        return None
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, dict):
        text = content.get("text", "")
        return text.strip() if not _is_empty(text) else None
    if isinstance(content, list):
        parts = [
            item.get("text", "").strip() if isinstance(item, dict) and item.get("type") == "text"
            else (item.strip() if isinstance(item, str) else "")
            for item in content
        ]
        result = " ".join(t for t in parts if t and not _is_empty(t))
        return result if result else None
    return str(content).strip() if not _is_empty(content) else None


def _classify_message(message):
    content = _extract_content_string(getattr(message, "content", None))
    if isinstance(message, HumanMessage):
        return ("Control" if content and content.strip() == "Continue" else "User", content)
    if isinstance(message, ToolMessage):
        return ("Data", content)
    if isinstance(message, AIMessage):
        return ("Agent", content)
    return ("System", content)


class WebSSECallback(BaseCallbackHandler):
    """LangChain callback that emits SSE events onto the job's asyncio queue."""

    def __init__(self, job, provider: str | None = None) -> None:
        super().__init__()
        self._job = job
        self._provider = provider
        self._lock = threading.Lock()
        # run_id -> model_id captured at start so end-of-call can price it.
        self._run_models: dict[Any, str] = {}

    def _emit(self, event: dict) -> None:
        json_str = json.dumps(event)
        self._job._loop.call_soon_threadsafe(
            self._job._event_queue.put_nowait, json_str
        )

    def _record_start(self, serialized, run_id) -> None:
        model = _model_from_serialized(serialized)
        if run_id is not None and model:
            with self._lock:
                self._run_models[run_id] = model

    def on_chat_model_start(self, serialized: dict, messages: list, *, run_id=None, **kwargs) -> None:
        self._record_start(serialized, run_id)
        self._emit({"type": "stats_update", "payload": {"llm_calls_delta": 1}})

    def on_llm_start(self, serialized: dict, prompts: list, *, run_id=None, **kwargs) -> None:
        self._record_start(serialized, run_id)

    def on_llm_end(self, response: LLMResult, *, run_id=None, **kwargs) -> None:
        try:
            generation = response.generations[0][0]
        except (IndexError, TypeError):
            return
        usage = None
        if hasattr(generation, "message"):
            msg = generation.message
            if isinstance(msg, AIMessage) and hasattr(msg, "usage_metadata"):
                usage = msg.usage_metadata
        if not usage:
            with self._lock:
                if run_id is not None:
                    self._run_models.pop(run_id, None)
            return
        tokens_in = usage.get("input_tokens", 0)
        tokens_out = usage.get("output_tokens", 0)
        with self._lock:
            model_id = self._run_models.pop(run_id, None) if run_id is not None else None
        cost_delta = compute_cost(self._provider, model_id, tokens_in, tokens_out)
        self._emit({
            "type": "stats_update",
            "payload": {
                "tokens_in_delta": tokens_in,
                "tokens_out_delta": tokens_out,
                "cost_delta": round(cost_delta, 6),
            },
        })

    def on_tool_start(self, serialized: dict, input_str: str, **kwargs) -> None:
        tool_name = serialized.get("name", "unknown")
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        self._emit({"type": "stats_update", "payload": {"tool_calls_delta": 1}})
        self._emit({
            "type": "tool_call",
            "payload": {"timestamp": ts, "tool_name": tool_name, "args": str(input_str)[:200]},
        })


def _research_round(count: int, total: int) -> int:
    """Bull→Bear alternation: 2 turns per round."""
    if total <= 0:
        return max(1, (count + 1) // 2)
    return min(total, max(1, (count + 1) // 2))


def _risk_round(count: int, total: int) -> int:
    """Aggressive→Conservative→Neutral cycle: 3 turns per round."""
    if total <= 0:
        return max(1, (count + 2) // 3)
    return min(total, max(1, (count + 2) // 3))


def translate_chunk_to_events(
    chunk: dict,
    buffer: MessageBuffer,
    analysts: list[str],
    prev_statuses: dict,
    debate_tracker: dict,
    max_debate_rounds: int = 0,
    max_risk_discuss_rounds: int = 0,
) -> list[dict]:
    """Port of cli/main.py:1056-1153. Returns SSE event dicts.

    ``debate_tracker`` is a mutable dict the caller persists across chunks; we
    use it to detect which debater spoke last by length-diffing their history.
    """
    events: list[dict] = []
    ts = datetime.datetime.now().strftime("%H:%M:%S")

    def emit_agent_status(agent: str, status: str) -> None:
        team = TEAM_MAP.get(agent, "Unknown")
        events.append({
            "type": "agent_status",
            "payload": {"agent": agent, "team": team, "status": status},
        })

    def emit_report(section: str, content: str, is_final: bool = False) -> None:
        events.append({
            "type": "report_update",
            "payload": {
                "section": section,
                "title": SECTION_TITLES.get(section, section),
                "content": content,
                "is_final": is_final,
            },
        })

    # Process messages
    for message in chunk.get("messages", []):
        msg_id = getattr(message, "id", None)
        if msg_id is not None:
            if msg_id in buffer._processed_message_ids:
                continue
            buffer._processed_message_ids.add(msg_id)

        msg_type, content = _classify_message(message)
        if content and content.strip():
            buffer.add_message(msg_type, content)
            events.append({
                "type": "message",
                "payload": {"timestamp": ts, "msg_type": msg_type, "content": content[:300]},
            })

        if hasattr(message, "tool_calls") and message.tool_calls:
            for tc in message.tool_calls:
                name = tc["name"] if isinstance(tc, dict) else tc.name
                args = tc["args"] if isinstance(tc, dict) else tc.args
                buffer.add_tool_call(name, args)

    # Analyst statuses
    selected = buffer.selected_analysts
    found_active = False
    for analyst_key in ANALYST_ORDER:
        if analyst_key not in selected:
            continue
        agent_name = ANALYST_AGENT_NAMES[analyst_key]
        report_key = ANALYST_REPORT_MAP[analyst_key]
        if chunk.get(report_key):
            old = buffer.report_sections.get(report_key)
            buffer.update_report_section(report_key, chunk[report_key])
            if chunk[report_key] != old:
                emit_report(report_key, chunk[report_key], is_final=False)
        has_report = bool(buffer.report_sections.get(report_key))
        if has_report:
            if buffer.agent_status.get(agent_name) != "completed":
                buffer.update_agent_status(agent_name, "completed")
        elif not found_active:
            found_active = True
            if buffer.agent_status.get(agent_name) != "in_progress":
                buffer.update_agent_status(agent_name, "in_progress")
        else:
            if buffer.agent_status.get(agent_name) == "pending":
                pass  # stay pending

    # Emit status changes
    for agent, new_status in buffer.agent_status.items():
        if prev_statuses.get(agent) != new_status:
            emit_agent_status(agent, new_status)
            prev_statuses[agent] = new_status

    # Research team — bull/bear debating — trigger bull researcher in_progress when all analysts done
    all_analysts_done = all(
        buffer.agent_status.get(ANALYST_AGENT_NAMES[k]) == "completed"
        for k in selected
        if k in ANALYST_AGENT_NAMES
    )
    if all_analysts_done and buffer.agent_status.get("Bull Researcher") == "pending":
        buffer.update_agent_status("Bull Researcher", "in_progress")
        buffer.update_agent_status("Bear Researcher", "in_progress")
        for agent in ("Bull Researcher", "Bear Researcher"):
            if prev_statuses.get(agent) != "in_progress":
                emit_agent_status(agent, "in_progress")
                prev_statuses[agent] = "in_progress"

    # Investment debate state
    if chunk.get("investment_debate_state"):
        debate = chunk["investment_debate_state"]
        bull = debate.get("bull_history", "").strip()
        bear = debate.get("bear_history", "").strip()
        judge = debate.get("judge_decision", "").strip()
        count = int(debate.get("count", 0) or 0)

        if bull or bear:
            for agent in ("Bull Researcher", "Bear Researcher", "Research Manager"):
                if buffer.agent_status.get(agent) not in ("in_progress", "completed"):
                    buffer.update_agent_status(agent, "in_progress")
        if bull:
            content = f"### Bull Researcher Analysis\n{bull}"
            buffer.update_report_section("investment_plan", content)
            emit_report("investment_plan", content)
        if bear:
            content = f"### Bear Researcher Analysis\n{bear}"
            buffer.update_report_section("investment_plan", content)
            emit_report("investment_plan", content)
        if judge:
            content = f"### Research Manager Decision\n{judge}"
            buffer.update_report_section("investment_plan", content)
            emit_report("investment_plan", content, is_final=True)
            for agent in ("Bull Researcher", "Bear Researcher", "Research Manager"):
                buffer.update_agent_status(agent, "completed")
            buffer.update_agent_status("Trader", "in_progress")
            for agent, s in [("Bull Researcher", "completed"), ("Bear Researcher", "completed"),
                              ("Research Manager", "completed"), ("Trader", "in_progress")]:
                if prev_statuses.get(agent) != s:
                    emit_agent_status(agent, s)
                    prev_statuses[agent] = s

        # Diff against prior chunk to find latest speaker.
        prev_bull_len = debate_tracker.get("research_bull_len", 0)
        prev_bear_len = debate_tracker.get("research_bear_len", 0)
        prev_judge_len = debate_tracker.get("research_judge_len", 0)
        latest_speaker = debate_tracker.get("research_latest", "bull")
        if judge and len(judge) > prev_judge_len:
            latest_speaker = "manager"
        elif len(bear) > prev_bear_len:
            latest_speaker = "bear"
        elif len(bull) > prev_bull_len:
            latest_speaker = "bull"

        if (
            len(bull) > prev_bull_len
            or len(bear) > prev_bear_len
            or len(judge) > prev_judge_len
        ):
            events.append({
                "type": "debate_update",
                "payload": {
                    "team": "research",
                    "round": _research_round(count, max_debate_rounds),
                    "total_rounds": max_debate_rounds,
                    "bull": bull,
                    "bear": bear,
                    "manager": judge if judge else None,
                    "latest_speaker": latest_speaker,
                    "is_final": bool(judge),
                },
            })

        debate_tracker["research_bull_len"] = len(bull)
        debate_tracker["research_bear_len"] = len(bear)
        debate_tracker["research_judge_len"] = len(judge)
        debate_tracker["research_latest"] = latest_speaker

    # Trading team
    if chunk.get("trader_investment_plan"):
        buffer.update_report_section("trader_investment_plan", chunk["trader_investment_plan"])
        emit_report("trader_investment_plan", chunk["trader_investment_plan"])
        if buffer.agent_status.get("Trader") != "completed":
            buffer.update_agent_status("Trader", "completed")
            buffer.update_agent_status("Aggressive Analyst", "in_progress")
            for agent, s in [("Trader", "completed"), ("Aggressive Analyst", "in_progress")]:
                if prev_statuses.get(agent) != s:
                    emit_agent_status(agent, s)
                    prev_statuses[agent] = s

    # Risk debate state
    if chunk.get("risk_debate_state"):
        risk = chunk["risk_debate_state"]
        agg = risk.get("aggressive_history", "").strip()
        con = risk.get("conservative_history", "").strip()
        neu = risk.get("neutral_history", "").strip()
        judge = risk.get("judge_decision", "").strip()
        count = int(risk.get("count", 0) or 0)
        latest_from_state = (risk.get("latest_speaker") or "").strip().lower()

        if agg:
            if buffer.agent_status.get("Aggressive Analyst") != "completed":
                buffer.update_agent_status("Aggressive Analyst", "in_progress")
            content = f"### Aggressive Analyst Analysis\n{agg}"
            buffer.update_report_section("final_trade_decision", content)
            emit_report("final_trade_decision", content)
        if con:
            if buffer.agent_status.get("Conservative Analyst") != "completed":
                buffer.update_agent_status("Conservative Analyst", "in_progress")
            content = f"### Conservative Analyst Analysis\n{con}"
            buffer.update_report_section("final_trade_decision", content)
            emit_report("final_trade_decision", content)
        if neu:
            if buffer.agent_status.get("Neutral Analyst") != "completed":
                buffer.update_agent_status("Neutral Analyst", "in_progress")
            content = f"### Neutral Analyst Analysis\n{neu}"
            buffer.update_report_section("final_trade_decision", content)
            emit_report("final_trade_decision", content)
        if judge:  # noqa: SIM102  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            if buffer.agent_status.get("Portfolio Manager") != "completed":
                content = f"### Portfolio Manager Decision\n{judge}"
                buffer.update_report_section("final_trade_decision", content)
                emit_report("final_trade_decision", content, is_final=True)
                for agent in ("Aggressive Analyst", "Conservative Analyst", "Neutral Analyst", "Portfolio Manager"):
                    buffer.update_agent_status(agent, "completed")
                for agent in ("Aggressive Analyst", "Conservative Analyst", "Neutral Analyst", "Portfolio Manager"):
                    if prev_statuses.get(agent) != "completed":
                        emit_agent_status(agent, "completed")
                        prev_statuses[agent] = "completed"

        prev_agg_len = debate_tracker.get("risk_agg_len", 0)
        prev_con_len = debate_tracker.get("risk_con_len", 0)
        prev_neu_len = debate_tracker.get("risk_neu_len", 0)
        prev_judge_len = debate_tracker.get("risk_judge_len", 0)

        if judge and len(judge) > prev_judge_len:
            latest_speaker = "judge"
        elif latest_from_state in {"risky", "aggressive"} and len(agg) > prev_agg_len:
            latest_speaker = "aggressive"
        elif latest_from_state in {"safe", "conservative"} and len(con) > prev_con_len:
            latest_speaker = "conservative"
        elif latest_from_state == "neutral" and len(neu) > prev_neu_len:
            latest_speaker = "neutral"
        elif len(agg) > prev_agg_len:
            latest_speaker = "aggressive"
        elif len(con) > prev_con_len:
            latest_speaker = "conservative"
        elif len(neu) > prev_neu_len:
            latest_speaker = "neutral"
        else:
            latest_speaker = debate_tracker.get("risk_latest", "aggressive")

        if (
            len(agg) > prev_agg_len
            or len(con) > prev_con_len
            or len(neu) > prev_neu_len
            or len(judge) > prev_judge_len
        ):
            events.append({
                "type": "debate_update",
                "payload": {
                    "team": "risk",
                    "round": _risk_round(count, max_risk_discuss_rounds),
                    "total_rounds": max_risk_discuss_rounds,
                    "aggressive": agg,
                    "conservative": con,
                    "neutral": neu,
                    "judge": judge if judge else None,
                    "latest_speaker": latest_speaker,
                    "is_final": bool(judge),
                },
            })

        debate_tracker["risk_agg_len"] = len(agg)
        debate_tracker["risk_con_len"] = len(con)
        debate_tracker["risk_neu_len"] = len(neu)
        debate_tracker["risk_judge_len"] = len(judge)
        debate_tracker["risk_latest"] = latest_speaker

    return events
