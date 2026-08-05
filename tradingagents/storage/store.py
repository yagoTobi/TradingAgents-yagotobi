"""Storage backend selector for the web layer.

Phase C cloud deploy needs DynamoDB on AWS, SQLite locally. CLI and batch
tools still use the SQLite free-function API directly — that path is
local-only and stays unchanged. Only the FastAPI worker + reports router
go through this protocol.

Selection: ``TRADINGAGENTS_STORAGE`` env var. Default = ``local``.
"""

from __future__ import annotations

import os
from typing import Iterable, Optional, Protocol


class AnalysisStoreBackend(Protocol):
    """Subset of analysis_store ops needed by web worker + reports router."""

    def record_run_started(
        self,
        *,
        run_id: str,
        ticker: str,
        trade_date: str,
        started_at: float,
        job_id: Optional[str] = None,
        source: str = "web",
        llm_provider: Optional[str] = None,
        deep_think_llm: Optional[str] = None,
        quick_think_llm: Optional[str] = None,
        analysts: Optional[list[str]] = None,
        research_depth: Optional[int] = None,
        output_language: Optional[str] = None,
    ) -> None: ...

    def record_run_completed(
        self,
        *,
        run_id: str,
        completed_at: float,
        rating_raw: Optional[str],
        decision_bucket: Optional[str],
        price_target: Optional[float],
        horizon_days_min: Optional[int],
        horizon_days_max: Optional[int],
        horizon_raw: Optional[str],
        llm_calls: int,
        tool_calls: int,
        tokens_in: int,
        tokens_out: int,
        cost_usd: float,
        state_log_path: Optional[str],
        reports_dir: Optional[str],
        pretty_report_dir: Optional[str],
        state_summary: Optional[dict],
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

    def get_run(self, run_id: str) -> Optional[dict]: ...

    def get_run_by_key(self, ticker: str, trade_date: str) -> Optional[dict]: ...

    def get_run_by_job_id(self, job_id: str) -> Optional[dict]: ...

    def list_runs(
        self,
        *,
        ticker: Optional[str] = None,
        decision_bucket: Optional[str] = None,
        from_date: Optional[str] = None,
        to_date: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]: ...


_cached_store: Optional[AnalysisStoreBackend] = None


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
