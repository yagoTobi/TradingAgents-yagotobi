"""Storage backend selector for the web layer.

Phase C cloud deploy needs DynamoDB on AWS, SQLite locally. CLI and batch
tools still use the SQLite free-function API directly — that path is
local-only and stays unchanged. Only the FastAPI worker + reports router
go through this protocol.

Selection: ``TRADINGAGENTS_STORAGE`` env var. Default = ``local``.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from typing import Protocol


class AnalysisStoreBackend(Protocol):
    """Subset of analysis_store ops needed by web worker + reports router."""

    def record_run_started(
        self,
        *,
        run_id: str,
        ticker: str,
        trade_date: str,
        started_at: float,
        job_id: str | None = None,
        source: str = "web",
        llm_provider: str | None = None,
        deep_think_llm: str | None = None,
        quick_think_llm: str | None = None,
        analysts: list[str] | None = None,
        research_depth: int | None = None,
        output_language: str | None = None,
    ) -> None: ...

    def record_run_completed(
        self,
        *,
        run_id: str,
        completed_at: float,
        rating_raw: str | None,
        decision_bucket: str | None,
        price_target: float | None,
        horizon_days_min: int | None,
        horizon_days_max: int | None,
        horizon_raw: str | None,
        llm_calls: int,
        tool_calls: int,
        tokens_in: int,
        tokens_out: int,
        cost_usd: float,
        state_log_path: str | None,
        reports_dir: str | None,
        pretty_report_dir: str | None,
        state_summary: dict | None,
    ) -> None: ...

    def record_run_failed(
        self,
        *,
        run_id: str,
        failed_at: float,
        status: str = "error",
    ) -> None: ...

    def record_run_progress(
        self,
        *,
        run_id: str,
        progress_json: str,
        progress_updated_at: float,
    ) -> None: ...

    def reconcile_orphaned_runs(self, *, live_job_ids: Iterable[str]) -> int: ...

    def get_run(self, run_id: str) -> dict | None: ...

    def get_run_by_key(self, ticker: str, trade_date: str) -> dict | None: ...

    def get_run_by_job_id(self, job_id: str) -> dict | None: ...

    def list_runs(
        self,
        *,
        ticker: str | None = None,
        decision_bucket: str | None = None,
        from_date: str | None = None,
        to_date: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]: ...


_cached_store: AnalysisStoreBackend | None = None


def get_store() -> AnalysisStoreBackend:
    """Return the configured backend. Cached after first call."""
    global _cached_store
    if _cached_store is not None:
        return _cached_store

    mode = os.environ.get("TRADINGAGENTS_STORAGE", "local").lower()
    if mode == "cloud":
        from tradingagents.storage.dynamo_store import DynamoAnalysisStore
        _cached_store = DynamoAnalysisStore()
    else:
        from tradingagents.storage.sqlite_store import SqliteAnalysisStore
        _cached_store = SqliteAnalysisStore()
    return _cached_store


def reset_store_cache() -> None:
    """Test hook — drop the cached backend so env-var changes take effect."""
    global _cached_store
    _cached_store = None
