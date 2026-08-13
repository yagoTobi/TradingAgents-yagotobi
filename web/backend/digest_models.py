"""Canonical API contracts for the YouTube and analyst digest."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, TypeAdapter


class DigestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LocalOnlyUnavailable(DigestModel):
    available: Literal[False] = False
    reason: str = "local-only"


class DigestVideoTicker(DigestModel):
    ticker: str
    ticker_unverified: bool | None = None
    stance: str | None = None
    held: bool | None = None
    matched_symbol: str | None = None
    cross_ref_status: str | None = None


class DigestBulletsOk(DigestModel):
    status: Literal["ok"]
    partial: bool
    headline: str | None = None
    bullets: list[str]


class DigestBulletsError(DigestModel):
    status: Literal["error"]
    partial: bool
    bullets: list[str]
    error: str
    error_type: str


DigestBulletsPayload = Annotated[
    DigestBulletsOk | DigestBulletsError,
    Field(discriminator="status"),
]
DIGEST_BULLETS_ADAPTER = TypeAdapter(DigestBulletsPayload)


class DigestVideoReport(DigestModel):
    summary: str | None = None
    bullets: DigestBulletsPayload | None = None
    overall_stance: str | None = None
    summary_model: str | None = None
    summary_provider: str | None = None
    summary_cost_usd: float | None = None
    cost_estimated: bool | None = None
    summarized_at: str | None = None


class DigestVideoFreshness(DigestModel):
    fetched_at: str | None = None
    summarized_at: str | None = None


class DigestVideoItem(DigestModel):
    video_id: str
    channel_id: str | None = None
    channel_name: str | None = None
    lang: str | None = None
    title: str | None = None
    published_at: str | None = None
    url: str | None = None
    transcript_status: str | None = None
    fetched_at: str | None = None
    report: DigestVideoReport | None = None
    tickers: list[DigestVideoTicker]
    wallet_relevant: bool
    freshness: DigestVideoFreshness


class DigestVideosResponse(DigestModel):
    items: list[DigestVideoItem]
    total: int
    limit: int
    offset: int
    generated_at: str


class DigestAnalystView(DigestModel):
    channel_id: str
    channel_name: str | None = None
    rolling_summary: str | None = None
    window_n: int | None = None
    updated_at: str | None = None


class DigestAnalystsResponse(DigestModel):
    items: list[DigestAnalystView]
    total: int
    generated_at: str


class DigestDataromaItem(DigestModel):
    kind: str
    investor_code: str
    derived_summary: str | None = None
    source_url: str | None = None
    as_of: str
    last_checked_at: str | None = None
    lag_note: str


class DigestDataromaResponse(DigestModel):
    items: list[DigestDataromaItem]
    total: int
    as_of: str | None = None
    lag_note: str
    generated_at: str


class DigestRefreshCreatedResponse(DigestModel):
    available: Literal[True] = True
    job_id: str
    status: Literal["queued"]


class DigestRefreshStatusResponse(DigestModel):
    job_id: str
    pipeline: str
    status: Literal["queued", "running", "done", "error"]
    sources: list[str]
    counts: dict[str, JsonValue]
    errors: dict[str, JsonValue]
    started_at: str | None = None
    ended_at: str | None = None
    generated_at: str


class SuperinvestorActivityItem(DigestModel):
    guid: str
    manager_code: str
    manager_name: str
    filing_quarter: str | None = None
    published_at: str | None = None
    source_url: str | None = None
    actions: dict[str, list[str]]


class SuperinvestorOpportunity(DigestModel):
    symbol: str
    company_name: str | None = None
    score: int
    manager_count: int
    managers: list[str]
    action_counts: dict[str, int]
    latest_at: str | None = None
    filing_quarter: str | None = None
    owned: bool
    watchlisted: bool
    sec_manager_count: int
    rationale: list[str]


class SuperinvestorManagerItem(DigestModel):
    manager_code: str
    display_name: str
    cik_configured: bool
    enabled: bool
    priority: int
    source_url: str | None = None
    last_activity_at: str | None = None
    latest_quarter: str | None = None


class SuperinvestorStats(DigestModel):
    candidate_count: int
    portfolio_signal_count: int
    active_manager_count: int
    latest_quarter: str | None = None
    sec_manager_count: int


class SuperinvestorOverviewResponse(DigestModel):
    opportunities: list[SuperinvestorOpportunity]
    portfolio_signals: list[SuperinvestorOpportunity]
    recent_activity: list[SuperinvestorActivityItem]
    managers: list[SuperinvestorManagerItem]
    stats: SuperinvestorStats
    lag_note: str
    generated_at: str
