"""In-flight progress snapshotting for the analysis worker.

``ProgressSnapshotter`` maintains a running mirror of the frontend's
``AnalysisState`` (see ``web/frontend/src/hooks/useAnalysisState.ts``) by
replaying the exact same SSE event stream the browser consumes. Because it
applies the identical reducer transitions, the serialised JSON is
information-complete for a later straight replay/rehydration (T15): JSON ->
reducer state is a direct mapping.

Design constraints (from the task brief / D2):
- Snapshots are OVERWRITTEN in one mutable ``progress_json`` column per run —
  never an append-only event log.
- Only serialisable UI state is persisted — never raw LangChain objects or
  full transcripts.
- Persistence is best-effort: a write is throttled to at most once per
  ``interval`` seconds EXCEPT for high-value transitions (agent-status change
  or a terminal event), which always flush. A chatty run therefore cannot
  hammer SQLite.
- The message feed is capped at 50 entries, newest-first, matching the
  frontend cap.
"""

from __future__ import annotations

import json
import threading
import time
import traceback
import uuid
from collections.abc import Callable
from typing import Any

# Mirror of useAnalysisState.ts buildInitialTeams()/TEAM_ORDER/SECTION_TITLES.
# Kept local (not imported from sse_handler) so this module owns its own copy
# of the frontend contract and sse_handler stays untouched.
_ANALYST_AGENTS = {
    "market": "Market Analyst",
    "social": "Social Analyst",
    "news": "News Analyst",
    "fundamentals": "Fundamentals Analyst",
}

_FIXED_TEAMS = {
    "Research Team": ["Bull Researcher", "Bear Researcher", "Research Manager"],
    "Trading Team": ["Trader"],
    "Risk Management": ["Aggressive Analyst", "Neutral Analyst", "Conservative Analyst"],
    "Portfolio Management": ["Portfolio Manager"],
}

TEAM_ORDER = [
    "Analyst Team",
    "Research Team",
    "Trading Team",
    "Risk Management",
    "Portfolio Management",
]

SECTION_TITLES = {
    "market_report": "Market Analysis",
    "sentiment_report": "Social Sentiment",
    "news_report": "News Analysis",
    "fundamentals_report": "Fundamentals Analysis",
    "investment_plan": "Research Team Decision",
    "trader_investment_plan": "Trading Team Plan",
    "final_trade_decision": "Portfolio Manager Decision",
}

_MESSAGE_CAP = 50
_HIGH_VALUE_TERMINAL = frozenset({"analysis_complete", "error", "stream_end"})

DEFAULT_INTERVAL_SECONDS = 3.0


def _build_initial_teams(analysts: list[str]) -> list[dict]:
    """Port of useAnalysisState.ts buildInitialTeams()."""
    groups: dict[str, dict] = {t: {"team": t, "agents": []} for t in TEAM_ORDER}
    for a in analysts:
        name = _ANALYST_AGENTS.get(a)
        if name:
            groups["Analyst Team"]["agents"].append(
                {"agent": name, "team": "Analyst Team", "status": "pending"}
            )
    for team, agents in _FIXED_TEAMS.items():
        for name in agents:
            groups[team]["agents"].append(
                {"agent": name, "team": team, "status": "pending"}
            )
    return [groups[t] for t in TEAM_ORDER if groups[t]["agents"]]


class ProgressSnapshotter:
    """Replays emitted SSE events into a mirror of the frontend AnalysisState.

    Thread-safe: ``observe``/``maybe_write`` may be invoked from the worker
    thread and from LangChain callback threads that emit stats/tool events.
    """

    def __init__(
        self,
        analysts: list[str],
        ticker: str,
        analysis_date: str,
        job_id: str | None,
        *,
        interval: float = DEFAULT_INTERVAL_SECONDS,
        time_fn: Callable[[], float] = time.time,
    ) -> None:
        self._interval = float(interval)
        self._time_fn = time_fn
        self._lock = threading.Lock()
        self._last_write_at: float | None = None

        teams = _build_initial_teams(list(analysts))
        agents_total = sum(len(t["agents"]) for t in teams)
        self._state: dict[str, Any] = {
            "status": "running",
            "jobId": job_id,
            "ticker": ticker,
            "analysisDate": analysis_date,
            "decision": None,
            "agentTeams": teams,
            "messages": [],
            # Frontend models this as a Map; the natural JSON form is an ordered
            # object keyed by section. T15 rebuilds the Map from its entries.
            "reportSections": {},
            "activeReportSection": None,
            "researchDebate": None,
            "riskDebate": None,
            "stats": {
                "llm_calls": 0,
                "tool_calls": 0,
                "tokens_in": 0,
                "tokens_out": 0,
                "cost_usd": 0,
                "elapsed_seconds": 0,
                "agents_completed": 0,
                "agents_total": agents_total,
            },
            "errorMessage": None,
            "streamDone": False,
        }

    # ---------- event ingestion (mirror of the reducer) ----------

    def observe(self, event: dict) -> bool:
        """Apply one emitted SSE event to the mirror state.

        Returns True when the event is "high value" and should force an
        immediate snapshot write regardless of the throttle interval: an
        agent-status transition that actually changed a status, or a terminal
        event (analysis_complete / error / stream_end).
        """
        etype = event.get("type")
        payload = event.get("payload") or {}
        with self._lock:
            if etype == "agent_status":
                return self._apply_agent_status(payload)
            handler = self._HANDLERS.get(etype)
            if handler is not None:
                handler(self, payload)
            return etype in _HIGH_VALUE_TERMINAL

    def _apply_agent_status(self, payload: dict) -> bool:
        agent = payload.get("agent")
        status = payload.get("status")
        changed = False
        for group in self._state["agentTeams"]:
            for a in group["agents"]:
                if a["agent"] == agent and a["status"] != status:
                    a["status"] = status
                    changed = True
        completed = sum(
            1
            for group in self._state["agentTeams"]
            for a in group["agents"]
            if a["status"] == "completed"
        )
        self._state["stats"]["agents_completed"] = completed
        return changed

    def _apply_message(self, payload: dict) -> None:
        entry = {
            "id": str(uuid.uuid4()),
            "timestamp": payload.get("timestamp"),
            "msg_type": payload.get("msg_type"),
            "content": payload.get("content"),
        }
        self._state["messages"] = ([entry] + self._state["messages"])[:_MESSAGE_CAP]

    def _apply_tool_call(self, payload: dict) -> None:
        tool_name = payload.get("tool_name", "")
        args = str(payload.get("args", ""))
        entry = {
            "id": str(uuid.uuid4()),
            "timestamp": payload.get("timestamp"),
            "msg_type": "Tool",
            "content": f"{tool_name}({args[:80]})",
        }
        self._state["messages"] = ([entry] + self._state["messages"])[:_MESSAGE_CAP]

    def _apply_report_update(self, payload: dict) -> None:
        key = payload.get("section")
        if key is None:
            return
        self._state["reportSections"][key] = {
            "key": key,
            "title": SECTION_TITLES.get(key) or payload.get("title"),
            "content": payload.get("content"),
            "is_final": bool(payload.get("is_final")),
        }
        self._state["activeReportSection"] = key

    def _apply_stats_update(self, payload: dict) -> None:
        stats = self._state["stats"]
        if payload.get("llm_calls_delta") is not None:
            stats["llm_calls"] += payload["llm_calls_delta"]
        if payload.get("tool_calls_delta") is not None:
            stats["tool_calls"] += payload["tool_calls_delta"]
        if payload.get("tokens_in_delta") is not None:
            stats["tokens_in"] += payload["tokens_in_delta"]
        if payload.get("tokens_out_delta") is not None:
            stats["tokens_out"] += payload["tokens_out_delta"]
        if payload.get("cost_delta") is not None:
            stats["cost_usd"] += payload["cost_delta"]
        if payload.get("elapsed_seconds") is not None:
            stats["elapsed_seconds"] = payload["elapsed_seconds"]

    def _apply_debate_update(self, payload: dict) -> None:
        if payload.get("team") == "research":
            self._state["researchDebate"] = {
                "round": payload.get("round", 1),
                "total_rounds": payload.get("total_rounds", 0),
                "bull": payload.get("bull", ""),
                "bear": payload.get("bear", ""),
                "manager": payload.get("manager"),
                "latest_speaker": payload.get("latest_speaker", "bull"),
                "is_final": bool(payload.get("is_final")),
            }
        elif payload.get("team") == "risk":
            self._state["riskDebate"] = {
                "round": payload.get("round", 1),
                "total_rounds": payload.get("total_rounds", 0),
                "aggressive": payload.get("aggressive", ""),
                "conservative": payload.get("conservative", ""),
                "neutral": payload.get("neutral", ""),
                "judge": payload.get("judge"),
                "latest_speaker": payload.get("latest_speaker", "aggressive"),
                "is_final": bool(payload.get("is_final")),
            }

    def _apply_analysis_complete(self, payload: dict) -> None:
        self._state["status"] = "completed"
        self._state["decision"] = payload.get("decision")

    def _apply_error(self, payload: dict) -> None:
        self._state["status"] = "error"
        self._state["errorMessage"] = payload.get("message")

    def _apply_stream_end(self, payload: dict) -> None:
        self._state["streamDone"] = True

    _HANDLERS = {
        "message": _apply_message,
        "tool_call": _apply_tool_call,
        "report_update": _apply_report_update,
        "stats_update": _apply_stats_update,
        "debate_update": _apply_debate_update,
        "analysis_complete": _apply_analysis_complete,
        "error": _apply_error,
        "stream_end": _apply_stream_end,
    }

    # ---------- serialisation + persistence ----------

    def snapshot_dict(self) -> dict:
        """Return a deep-ish copy of the current mirror state (test/debug aid)."""
        with self._lock:
            return json.loads(json.dumps(self._state))

    def _serialize_locked(self) -> str:
        return json.dumps(self._state, ensure_ascii=False)

    def maybe_write(self, store: Any, run_id: str, *, force: bool = False) -> bool:
        """Persist the snapshot if forced or the throttle interval has elapsed.

        Best-effort: a store failure is caught and logged, never raised, so a
        DB hiccup can never abort the analysis. Returns True when a write was
        attempted (past the throttle gate), False when throttled or failed.
        """
        with self._lock:
            now = self._time_fn()
            if (
                not force
                and self._last_write_at is not None
                and (now - self._last_write_at) < self._interval
            ):
                return False
            self._last_write_at = now
            payload = self._serialize_locked()
        try:
            store.record_run_progress(
                run_id=run_id,
                progress_json=payload,
                progress_updated_at=int(now),
            )
        except Exception:
            traceback.print_exc()
            return False
        return True
