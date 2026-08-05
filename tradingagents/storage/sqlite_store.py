"""SQLite implementation of AnalysisStoreBackend — wraps existing free-function API."""

from __future__ import annotations

from typing import Iterable, Optional

from tradingagents.storage import analysis_store as _legacy


class SqliteAnalysisStore:
    """Thin OO wrapper over the existing free-function API in analysis_store.py.

    Each call opens a short-lived connection. Keeps code paths identical to
    the CLI/backfill flows, which already use ``open_db`` directly.
    """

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
    ) -> None:
        with _legacy.open_db() as conn:
            _legacy.record_run_started(
                conn,
                run_id=run_id,
                ticker=ticker,
                trade_date=trade_date,
                started_at=started_at,
                job_id=job_id,
                source=source,
                llm_provider=llm_provider,
                deep_think_llm=deep_think_llm,
                quick_think_llm=quick_think_llm,
                analysts=analysts,
                research_depth=research_depth,
                output_language=output_language,
            )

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
    ) -> None:
        with _legacy.open_db() as conn:
            _legacy.record_run_completed(
                conn,
                run_id=run_id,
                completed_at=completed_at,
                rating_raw=rating_raw,
                decision_bucket=decision_bucket,
                price_target=price_target,
                horizon_days_min=horizon_days_min,
                horizon_days_max=horizon_days_max,
                horizon_raw=horizon_raw,
                llm_calls=llm_calls,
                tool_calls=tool_calls,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                cost_usd=cost_usd,
                state_log_path=state_log_path,
                reports_dir=reports_dir,
                pretty_report_dir=pretty_report_dir,
                state_summary=state_summary,
            )

    def record_run_failed(
        self,
        *,
        run_id: str,
        failed_at: float,
        status: str = "error",
    ) -> None:
        with _legacy.open_db() as conn:
            _legacy.record_run_failed(
                conn, run_id=run_id, failed_at=failed_at, status=status
            )

    def record_run_progress(
        self,
        *,
        run_id: str,
        progress_json: str,
        progress_updated_at: float,
    ) -> None:
        with _legacy.open_db() as conn:
            _legacy.update_run_progress(
                conn,
                run_id=run_id,
                progress_json=progress_json,
                progress_updated_at=progress_updated_at,
            )

    def reconcile_orphaned_runs(self, *, live_job_ids: Iterable[str]) -> int:
        with _legacy.open_db() as conn:
            return _legacy.reconcile_orphaned_runs(conn, live_job_ids=live_job_ids)

    def get_run(self, run_id: str) -> Optional[dict]:
        with _legacy.open_db() as conn:
            return _legacy.get_run(conn, run_id)

    def get_run_by_key(self, ticker: str, trade_date: str) -> Optional[dict]:
        with _legacy.open_db() as conn:
            return _legacy.get_run_by_key(conn, ticker, trade_date)

    def get_run_by_job_id(self, job_id: str) -> Optional[dict]:
        with _legacy.open_db() as conn:
            return _legacy.get_run_by_job_id(conn, job_id)

    def list_runs(
        self,
        *,
        ticker: Optional[str] = None,
        decision_bucket: Optional[str] = None,
        from_date: Optional[str] = None,
        to_date: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        with _legacy.open_db() as conn:
            return _legacy.list_runs(
                conn,
                ticker=ticker,
                decision_bucket=decision_bucket,
                from_date=from_date,
                to_date=to_date,
                limit=limit,
                offset=offset,
            )
