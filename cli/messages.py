"""Message classification + analyst status transitions during graph streaming.

Pure functions over LangChain messages and graph chunks. No rendering.
"""

from __future__ import annotations

import ast

from tradingagents.roster import (
    ANALYST_AGENTS,
    ANALYST_ORDER,
    ANALYST_REPORT_MAP,
    FIXED_TEAMS,
)


def extract_content_string(content):
    """Extract string content from various message formats. Returns None if empty."""

    def is_empty(val):
        if val is None or val == '':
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

    if is_empty(content):
        return None

    if isinstance(content, str):
        return content.strip()

    if isinstance(content, dict):
        text = content.get('text', '')
        return text.strip() if not is_empty(text) else None

    if isinstance(content, list):
        text_parts = [
            item.get('text', '').strip() if isinstance(item, dict) and item.get('type') == 'text'
            else (item.strip() if isinstance(item, str) else '')
            for item in content
        ]
        result = ' '.join(t for t in text_parts if t and not is_empty(t))
        return result if result else None

    return str(content).strip() if not is_empty(content) else None


def classify_message_type(message) -> tuple[str, str | None]:
    """Classify LangChain message into (display_type, content_string_or_None)."""
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

    content = extract_content_string(getattr(message, 'content', None))

    if isinstance(message, HumanMessage):
        if content and content.strip() == "Continue":
            return ("Control", content)
        return ("User", content)

    if isinstance(message, ToolMessage):
        return ("Data", content)

    if isinstance(message, AIMessage):
        return ("Agent", content)

    return ("System", content)


def format_tool_args(args, max_length=80) -> str:
    """Format tool arguments for terminal display."""
    result = str(args)
    if len(result) > max_length:
        return result[:max_length - 3] + "..."
    return result


def update_research_team_status(message_buffer, status):
    """Update status for research team members (not Trader)."""
    research_team = FIXED_TEAMS["Research Team"]
    for agent in research_team:
        message_buffer.update_agent_status(agent, status)


def update_analyst_statuses(message_buffer, chunk):
    """Update analyst statuses based on accumulated report state.

    - Store new report content from the current chunk if present
    - Analysts with reports = completed
    - First analyst without report = in_progress
    - Remaining analysts without reports = pending
    - When all analysts done, set Bull Researcher to in_progress
    """
    selected = message_buffer.selected_analysts
    found_active = False

    for analyst_key in ANALYST_ORDER:
        if analyst_key not in selected:
            continue

        agent_name = ANALYST_AGENTS[analyst_key]
        report_key = ANALYST_REPORT_MAP[analyst_key]

        if chunk.get(report_key):
            message_buffer.update_report_section(report_key, chunk[report_key])

        has_report = bool(message_buffer.report_sections.get(report_key))

        if has_report:
            message_buffer.update_agent_status(agent_name, "completed")
        elif not found_active:
            message_buffer.update_agent_status(agent_name, "in_progress")
            found_active = True
        else:
            message_buffer.update_agent_status(agent_name, "pending")

    if not found_active and selected:  # noqa: SIM102  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
        if message_buffer.agent_status.get(FIXED_TEAMS["Research Team"][0]) == "pending":
            message_buffer.update_agent_status(FIXED_TEAMS["Research Team"][0], "in_progress")
