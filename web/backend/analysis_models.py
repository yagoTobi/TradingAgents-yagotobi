"""Canonical contracts for analysis events, progress snapshots, and reports."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, TypeAdapter


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


AgentStatus = Literal["pending", "in_progress", "completed", "error"]
RunStatus = Literal["idle", "queued", "running", "completed", "error", "interrupted", "cancelled"]


class AgentStatusPayload(ContractModel):
    agent: str
    team: str | None = None
    status: AgentStatus


class MessagePayload(ContractModel):
    timestamp: str
    msg_type: Literal["User", "Agent", "Data", "Control", "System", "Tool"]
    content: str


class ToolCallPayload(ContractModel):
    timestamp: str
    tool_name: str
    args: str


class ReportUpdatePayload(ContractModel):
    section: str
    title: str
    content: str
    is_final: bool


class StatsUpdatePayload(ContractModel):
    llm_calls_delta: int | None = None
    tool_calls_delta: int | None = None
    tokens_in_delta: int | None = None
    tokens_out_delta: int | None = None
    cost_delta: float | None = None
    elapsed_seconds: float | None = None


class DebateUpdatePayload(ContractModel):
    team: Literal["research", "risk"]
    round: int
    total_rounds: int
    bull: str | None = None
    bear: str | None = None
    manager: str | None = None
    aggressive: str | None = None
    conservative: str | None = None
    neutral: str | None = None
    judge: str | None = None
    latest_speaker: str
    is_final: bool


class AnalysisCompletePayload(ContractModel):
    decision: str


class ErrorPayload(ContractModel):
    message: str
    status: Literal["error", "interrupted", "cancelled"] = "error"


class EmptyPayload(ContractModel):
    pass


class AgentStatusEvent(ContractModel):
    type: Literal["agent_status"]
    payload: AgentStatusPayload


class MessageEvent(ContractModel):
    type: Literal["message"]
    payload: MessagePayload


class ToolCallEvent(ContractModel):
    type: Literal["tool_call"]
    payload: ToolCallPayload


class ReportUpdateEvent(ContractModel):
    type: Literal["report_update"]
    payload: ReportUpdatePayload


class StatsUpdateEvent(ContractModel):
    type: Literal["stats_update"]
    payload: StatsUpdatePayload


class DebateUpdateEvent(ContractModel):
    type: Literal["debate_update"]
    payload: DebateUpdatePayload


class AnalysisCompleteEvent(ContractModel):
    type: Literal["analysis_complete"]
    payload: AnalysisCompletePayload


class ErrorEvent(ContractModel):
    type: Literal["error"]
    payload: ErrorPayload


class StreamEndEvent(ContractModel):
    type: Literal["stream_end"]
    payload: EmptyPayload


AnalysisEvent = Annotated[
    AgentStatusEvent
    | MessageEvent
    | ToolCallEvent
    | ReportUpdateEvent
    | StatsUpdateEvent
    | DebateUpdateEvent
    | AnalysisCompleteEvent
    | ErrorEvent
    | StreamEndEvent,
    Field(discriminator="type"),
]
ANALYSIS_EVENT_ADAPTER = TypeAdapter(AnalysisEvent)


class AgentInfo(ContractModel):
    agent: str
    team: str
    status: AgentStatus


class TeamGroup(ContractModel):
    team: str
    agents: list[AgentInfo]


class MessageEntry(ContractModel):
    id: str
    timestamp: str
    msg_type: Literal["User", "Agent", "Data", "Control", "System", "Tool"]
    content: str


class ReportSection(ContractModel):
    key: str
    title: str
    content: str
    is_final: bool


class AnalysisStats(ContractModel):
    llm_calls: int
    tool_calls: int
    tokens_in: int
    tokens_out: int
    cost_usd: float
    elapsed_seconds: float
    agents_completed: int
    agents_total: int


class ResearchDebate(ContractModel):
    round: int
    total_rounds: int
    bull: str
    bear: str
    manager: str | None
    latest_speaker: Literal["bull", "bear", "manager"]
    is_final: bool


class RiskDebate(ContractModel):
    round: int
    total_rounds: int
    aggressive: str
    conservative: str
    neutral: str
    judge: str | None
    latest_speaker: Literal["aggressive", "conservative", "neutral", "judge"]
    is_final: bool


class ProgressSnapshot(ContractModel):
    status: RunStatus
    jobId: str | None
    ticker: str
    analysisDate: str
    decision: str | None
    agentTeams: list[TeamGroup]
    messages: list[MessageEntry]
    reportSections: dict[str, ReportSection]
    activeReportSection: str | None
    researchDebate: ResearchDebate | None
    riskDebate: RiskDebate | None
    stats: AnalysisStats
    errorMessage: str | None
    streamDone: bool


class ProgressResponse(ContractModel):
    job_id: str
    status: RunStatus
    snapshot: ProgressSnapshot | None
    progress_updated_at: int | None


class ReportSummary(ContractModel):
    run_id: str
    ticker: str
    trade_date: str
    modified_at: int | None
    started_at: int | None = None
    completed_at: int | None = None
    duration_seconds: float | None = None
    status: RunStatus
    decision: str | None = None
    decision_bucket: str | None = None
    price_target: float | None = None
    horizon_days_min: int | None = None
    horizon_days_max: int | None = None
    horizon_raw: str | None = None
    llm_provider: str | None = None
    deep_think_llm: str | None = None
    quick_think_llm: str | None = None
    llm_calls: int | None = None
    tool_calls: int | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost_usd: float | None = None
    source: str | None = None
    return_pct: float | None = None
    alpha_vs_market: float | None = None
    alpha_vs_sector: float | None = None
    was_correct: int | None = None


class ReportEnvelope(ContractModel):
    run_id: str
    ticker: str
    trade_date: str
    summary: ReportSummary
    state: JsonValue | None
    state_url: str | None = None


class ReportListResponse(ContractModel):
    reports: list[ReportSummary]
