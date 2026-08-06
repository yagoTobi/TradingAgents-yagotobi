"""SQLite implementation of AnalysisStoreBackend — wraps existing free-function API."""

from __future__ import annotations

from collections.abc import Iterable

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
        job_id: str | None = None,
        source: str = "web",
        llm_provider: str | None = None,
        deep_think_llm: str | None = None,
        quick_think_llm: str | None = None,
        analysts: list[str] | None = None,
        research_depth: int | None = None,
        output_language: str | None = None,
    ) -> None:
        """Insert the run row in the ``running`` state via a short-lived SQLite connection."""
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
    ) -> None:
        """Finalise the run with results and metrics via a short-lived SQLite connection."""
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
        """Mark the run ``error`` or ``cancelled`` via a short-lived SQLite connection."""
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
        """Persist the progress snapshot via a short-lived SQLite connection."""
        with _legacy.open_db() as conn:
            _legacy.update_run_progress(
                conn,
                run_id=run_id,
                progress_json=progress_json,
                progress_updated_at=progress_updated_at,
            )

    def reconcile_orphaned_runs(self, *, live_job_ids: Iterable[str]) -> int:
        """Interrupt orphaned runs and return the count, via a short-lived SQLite connection."""
        with _legacy.open_db() as conn:
            return _legacy.reconcile_orphaned_runs(conn, live_job_ids=live_job_ids)

    def get_run(self, run_id: str) -> dict | None:
        """Return the run row for ``run_id`` (SQLite), or ``None``."""
        with _legacy.open_db() as conn:
            return _legacy.get_run(conn, run_id)

    def get_run_by_key(self, ticker: str, trade_date: str) -> dict | None:
        """Return the most-recent run for ``ticker`` on ``trade_date`` (SQLite), or ``None``."""
        with _legacy.open_db() as conn:
            return _legacy.get_run_by_key(conn, ticker, trade_date)

    def get_run_by_job_id(self, job_id: str) -> dict | None:
        """Return the run linked to ``job_id`` (SQLite), or ``None``."""
        with _legacy.open_db() as conn:
            return _legacy.get_run_by_job_id(conn, job_id)

    def list_runs(
        self,
        *,
        ticker: str | None = None,
        decision_bucket: str | None = None,
        from_date: str | None = None,
        to_date: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        """Return runs newest-first for the given filters (SQLite), paged by limit/offset."""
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
