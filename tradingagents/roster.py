"""Single source of truth for the fork's agent/team roster.

Every fork-owned surface that needs to know the agent teams, the analyst
ordering, report-section titles, the report→finalizing-agent map, or the
agent→team map imports from here: the CLI (``cli/buffer.py``,
``cli/display.py``, ``cli/messages.py``), the web backend
(``web/backend/progress_snapshot.py``, ``web/backend/sse_handler.py``), and —
via the generated TypeScript module ``web/frontend/src/generated/roster.ts``
(produced by ``scripts/generate_roster_ts.py``) — the web frontend.

Do NOT change any string value here without also updating the task-2 roster
baseline: the SSE → UI agent-status handshake matches agents by *exact* string,
so a silent typo (e.g. a stray double space in ``"Bull Researcher"``) freezes
the browser's progress view without raising anywhere.
``scripts/generate_roster_ts.py --check`` is the CI drift gate that keeps the
TypeScript copy in lock-step with this file.

Deliberate placement / constraints:
- This module is **dependency-free** (pure data + two derived literals) so the
  codegen script can load it standalone via ``importlib`` without importing the
  ``tradingagents`` package or any third-party dependency.
- It lives at the package root, **not** under ``tradingagents/agents/`` or
  ``tradingagents/graph/`` — those are upstream (Tauric) and must stay
  untouched. The agent *display* names below intentionally match the upstream
  LangGraph node identifiers (e.g. "Bull Researcher") so the fork's UI can key
  off the same strings the graph emits.
"""

from __future__ import annotations

# Ordered analyst keys. Drives analyst status transitions and the ordering of
# the "Analyst Team" column.
ANALYST_ORDER: list[str] = ["market", "social", "news", "fundamentals"]

# Analyst key -> display agent name.
ANALYST_AGENTS: dict[str, str] = {
    "market": "Market Analyst",
    "social": "Social Analyst",
    "news": "News Analyst",
    "fundamentals": "Fundamentals Analyst",
}

# Fixed (always-run, not user-selectable) teams -> ordered agent display names.
FIXED_TEAMS: dict[str, list[str]] = {
    "Research Team": ["Bull Researcher", "Bear Researcher", "Research Manager"],
    "Trading Team": ["Trader"],
    "Risk Management": ["Aggressive Analyst", "Neutral Analyst", "Conservative Analyst"],
    "Portfolio Management": ["Portfolio Manager"],
}

# Team display order: the analyst column first, then the fixed teams.
TEAM_ORDER: list[str] = [
    "Analyst Team",
    "Research Team",
    "Trading Team",
    "Risk Management",
    "Portfolio Management",
]

# Report section key -> display title.
SECTION_TITLES: dict[str, str] = {
    "market_report": "Market Analysis",
    "sentiment_report": "Social Sentiment",
    "news_report": "News Analysis",
    "fundamentals_report": "Fundamentals Analysis",
    "investment_plan": "Research Team Decision",
    "trader_investment_plan": "Trading Team Plan",
    "final_trade_decision": "Portfolio Manager Decision",
}

# Report section key -> (analyst key used to gate the section, or None for a
# section produced by a fixed team; finalizing agent whose completion closes it).
SECTION_AGENT_MAP: dict[str, tuple[str | None, str]] = {
    "market_report": ("market", "Market Analyst"),
    "sentiment_report": ("social", "Social Analyst"),
    "news_report": ("news", "News Analyst"),
    "fundamentals_report": ("fundamentals", "Fundamentals Analyst"),
    "investment_plan": (None, "Research Manager"),
    "trader_investment_plan": (None, "Trader"),
    "final_trade_decision": (None, "Portfolio Manager"),
}

# Analyst key -> its report section key. Derived from SECTION_AGENT_MAP so it
# can never drift from it.
ANALYST_REPORT_MAP: dict[str, str] = {
    analyst_key: section
    for section, (analyst_key, _finalizing_agent) in SECTION_AGENT_MAP.items()
    if analyst_key is not None
}

# Agent display name -> team name. Derived from ANALYST_AGENTS + FIXED_TEAMS so
# the web SSE translator's team lookup is generated from the same roster.
TEAM_MAP: dict[str, str] = {
    **dict.fromkeys(ANALYST_AGENTS.values(), "Analyst Team"),
    **{agent: team for team, agents in FIXED_TEAMS.items() for agent in agents},
}
