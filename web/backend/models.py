from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class AnalysisRequest(BaseModel):
    """Request body to start an analysis: ticker, date, analyst selection, and LLM configuration."""

    ticker: str
    analysis_date: str
    analysts: list[Literal["market", "social", "news", "fundamentals"]]
    llm_provider: str
    deep_think_llm: str
    quick_think_llm: str
    max_debate_rounds: int = 1
    max_risk_discuss_rounds: int = 1
    output_language: str = "English"
    checkpoint_enabled: bool = False
    backend_url: str | None = None


class AnalysisResponse(BaseModel):
    """Response returned when an analysis job is accepted: its ``job_id`` and ``status``."""

    job_id: str
    status: str


class JobStatus(BaseModel):
    """Serialisable snapshot of a job's lifecycle for status and polling endpoints."""

    job_id: str
    status: str
    ticker: str
    analysis_date: str
    created_at: float
    completed_at: float | None
    decision: str | None
    error: str | None


class ErrorResponse(BaseModel):
    """Standard error envelope: a strict superset of the historical {"detail": ...} body."""

    detail: str
    code: str | None = None


ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    500: {"model": ErrorResponse},
}
