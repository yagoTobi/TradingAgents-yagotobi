from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from concurrent.futures import Future
from datetime import datetime, timedelta, timezone
from typing import Any, Final, TypeVar

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import JsonValue

from tradingagents.storage import news_store
from tradingagents.storage.artifacts import is_cloud_mode
from tradingagents.storage.news_store import RefreshInProgressError

from .digest_models import (
    DIGEST_BULLETS_ADAPTER,
    DigestAnalystsResponse,
    DigestAnalystView,
    DigestBulletsPayload,
    DigestDataromaItem,
    DigestDataromaResponse,
    DigestRefreshCreatedResponse,
    DigestRefreshStatusResponse,
    DigestVideoFreshness,
    DigestVideoItem,
    DigestVideoReport,
    DigestVideosResponse,
    DigestVideoTicker,
    LocalOnlyUnavailable,
)

router = APIRouter()

DEFAULT_REFRESH_SOURCES: Final = ("youtube", "transcripts", "dataroma", "summarize", "cross_ref")
YOUTUBE_REFRESH_SOURCES: Final = ("youtube", "transcripts", "summarize", "cross_ref")
SUPERINVESTOR_REFRESH_SOURCES: Final = ("dataroma_rss", "sec13f")
DIGEST_FETCH_TIMEOUT_S: Final = 10.0
DIGEST_RESUMMARIZE_TIMEOUT_S: Final = 120.0
DIGEST_REFRESH_STALE_AFTER: Final = timedelta(hours=6)
DATAROMA_LAG_NOTE: Final = "Dataroma 13F-derived data can lag manager filings and source refreshes."
DONE_WITH_STAGE_ERRORS_RULE: Final = (
    "done means every stage was attempted; per-source errors are recorded without aborting. "
    "error is reserved for jobs that could not run at all."
)

T = TypeVar("T")

# Lock-free: check-and-add runs before any await on the single-threaded event
# loop, so a concurrent POST for the same video_id is rejected without a lock.
_INFLIGHT_RESUMMARIZE: Final[set[str]] = set()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _cloud_unavailable() -> LocalOnlyUnavailable | None:
    if is_cloud_mode():
        return LocalOnlyUnavailable()
    return None


async def _run_blocking(
    request: Request,
    fn: Callable[[], T],
    *,
    timeout: float = DIGEST_FETCH_TIMEOUT_S,
) -> T:
    future = _submit_blocking(request, fn)
    return await asyncio.wait_for(asyncio.shield(asyncio.wrap_future(future)), timeout=timeout)


def _submit_blocking(request: Request, fn: Callable[[], T]) -> Future[T]:
    executor = getattr(request.app.state, "digest_executor", None)
    if executor is None:
        from .main import _digest_executor as default_executor

        executor = default_executor
    return executor.submit(fn)


def _loads_json(raw: str | None, fallback: JsonValue) -> JsonValue:
    if raw is None:
        return fallback
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return fallback


def _db_bool(value: Any) -> bool | None:
    if value is None:
        return None
    return bool(value)


def _load_bullets(raw: str | None) -> DigestBulletsPayload | None:
    value = _loads_json(raw, None)
    if value is None:
        return None
    return DIGEST_BULLETS_ADAPTER.validate_python(value)


def _video_filter_sql(channel_id: str | None, wallet_relevant: bool | None) -> tuple[str, list[Any]]:
    where: list[str] = []
    params: list[Any] = []
    if channel_id:
        where.append("v.channel_id = ?")
        params.append(channel_id)
    if wallet_relevant is True:
        where.append(
            "EXISTS (SELECT 1 FROM report_tickers rt "
            "WHERE rt.video_id = v.video_id AND rt.held = 1)"
        )
    if wallet_relevant is False:
        where.append(
            "NOT EXISTS (SELECT 1 FROM report_tickers rt "
            "WHERE rt.video_id = v.video_id AND rt.held = 1)"
        )
    if not where:
        return "", params
    return " WHERE " + " AND ".join(where), params


def _channel_name_lookup() -> dict[str, str]:
    from tradingagents.dataflows import youtube

    return youtube.channel_name_map()


def _video_item(
    row: dict[str, Any],
    channel_names: dict[str, str],
    tickers: list[dict[str, Any]] | None = None,
) -> DigestVideoItem:
    # Compatibility adapter for callers/tests using the former
    # ``_video_item(conn, row, channel_names)`` helper signature.
    if hasattr(row, "execute"):
        conn = row
        video = channel_names
        names = tickers if isinstance(tickers, dict) else {}
        report_row = news_store.get_video_report(conn, video["video_id"])
        ticker_rows = news_store.list_report_tickers(conn, video["video_id"])
        enriched = {
            **video,
            "report_summary": report_row.get("summary") if report_row else None,
            "report_bullets_json": report_row.get("bullets_json") if report_row else None,
            "report_overall_stance": report_row.get("overall_stance") if report_row else None,
            "report_summary_model": report_row.get("summary_model") if report_row else None,
            "report_summary_provider": report_row.get("summary_provider") if report_row else None,
            "report_summary_cost_usd": report_row.get("summary_cost_usd") if report_row else None,
            "report_cost_estimated": report_row.get("cost_estimated") if report_row else None,
            "report_summarized_at": report_row.get("summarized_at") if report_row else None,
        }
        return _video_item(enriched, names, ticker_rows)

    report = None
    if row.get("report_summary") is not None or row.get("report_bullets_json") is not None:
        report = {
            "summary": row.get("report_summary"),
            "bullets_json": row.get("report_bullets_json"),
            "overall_stance": row.get("report_overall_stance"),
            "summary_model": row.get("report_summary_model"),
            "summary_provider": row.get("report_summary_provider"),
            "summary_cost_usd": row.get("report_summary_cost_usd"),
            "cost_estimated": row.get("report_cost_estimated"),
            "summarized_at": row.get("report_summarized_at"),
        }
    tickers = [
        DigestVideoTicker(
            ticker=ticker["ticker"],
            ticker_unverified=_db_bool(ticker.get("ticker_unverified")),
            stance=ticker.get("stance"),
            held=_db_bool(ticker.get("held")),
            matched_symbol=ticker.get("matched_symbol"),
            cross_ref_status=ticker.get("cross_ref_status"),
        )
        for ticker in (tickers or [])
    ]
    video_report = None
    summarized_at = None
    if report is not None:
        summarized_at = report.get("summarized_at")
        video_report = DigestVideoReport(
            summary=report.get("summary"),
            bullets=_load_bullets(report.get("bullets_json")),
            overall_stance=report.get("overall_stance"),
            summary_model=report.get("summary_model"),
            summary_provider=report.get("summary_provider"),
            summary_cost_usd=report.get("summary_cost_usd"),
            cost_estimated=_db_bool(report.get("cost_estimated")),
            summarized_at=summarized_at,
        )
    return DigestVideoItem(
        video_id=row["video_id"],
        channel_id=row.get("channel_id"),
        channel_name=row.get("channel_name") or channel_names.get(row.get("channel_id")),
        lang=row.get("lang"),
        title=row.get("title"),
        published_at=row.get("published_at"),
        url=row.get("url"),
        transcript_status=row.get("transcript_status"),
        fetched_at=row.get("fetched_at"),
        report=video_report,
        tickers=tickers,
        wallet_relevant=any(ticker.held is True for ticker in tickers),
        freshness=DigestVideoFreshness(fetched_at=row.get("fetched_at"), summarized_at=summarized_at),
    )


def _read_videos(
    channel_id: str | None,
    wallet_relevant: bool | None,
    limit: int,
    offset: int,
) -> DigestVideosResponse:
    channel_names = _channel_name_lookup()
    with news_store.open_db() as conn:
        where_sql, params = _video_filter_sql(channel_id, wallet_relevant)
        total, rows = news_store.list_digest_video_rows(
            conn, where_sql=where_sql, params=params, limit=limit, offset=offset
        )
        grouped: dict[str, tuple[dict[str, Any], list[dict[str, Any]]]] = {}
        for row in rows:
            video_id = row["video_id"]
            base, ticker_rows = grouped.setdefault(video_id, (row, []))
            if row.get("ticker") is not None:
                ticker_rows.append({
                    "ticker": row["ticker"],
                    "ticker_unverified": row.get("ticker_unverified"),
                    "stance": row.get("ticker_stance"),
                    "held": row.get("ticker_held"),
                    "matched_symbol": row.get("ticker_matched_symbol"),
                    "cross_ref_status": row.get("ticker_cross_ref_status"),
                })
        items = [_video_item(row, channel_names, ticker_rows) for row, ticker_rows in grouped.values()]
    return DigestVideosResponse(items=items, total=total, limit=limit, offset=offset, generated_at=_now_iso())


def _resummarize_video(video_id: str) -> DigestVideoItem | None:
    from tradingagents.dataflows import summarize

    channel_names = _channel_name_lookup()
    with news_store.open_db() as conn:
        video = news_store.get_video(conn, video_id)
        if video is None:
            return None
        summarize.summarize_pending(conn, video_ids=[video_id], force=True)
        report = news_store.get_video_report(conn, video_id)
        tickers = news_store.list_report_tickers(conn, video_id)
        enriched = {
            **video,
            "report_summary": report.get("summary") if report else None,
            "report_bullets_json": report.get("bullets_json") if report else None,
            "report_overall_stance": report.get("overall_stance") if report else None,
            "report_summary_model": report.get("summary_model") if report else None,
            "report_summary_provider": report.get("summary_provider") if report else None,
            "report_summary_cost_usd": report.get("summary_cost_usd") if report else None,
            "report_cost_estimated": report.get("cost_estimated") if report else None,
            "report_summarized_at": report.get("summarized_at") if report else None,
        }
        return _video_item(enriched, channel_names, tickers)


def _read_analysts() -> DigestAnalystsResponse:
    channel_names = _channel_name_lookup()
    with news_store.open_db() as conn:
        rows = conn.execute(
            """
            SELECT a.*,
                (SELECT v.channel_name FROM videos v
                 WHERE v.channel_id = a.channel_id AND v.channel_name IS NOT NULL
                 ORDER BY v.published_at DESC LIMIT 1) AS channel_name
            FROM analyst_views a
            ORDER BY a.updated_at DESC, a.channel_id
            """
        ).fetchall()
        items = []
        for row in rows:
            data = dict(row)
            data["channel_name"] = data.get("channel_name") or channel_names.get(data["channel_id"])
            items.append(DigestAnalystView(**data))
    return DigestAnalystsResponse(items=items, total=len(items), generated_at=_now_iso())


def _read_dataroma() -> DigestDataromaResponse:
    with news_store.open_db() as conn:
        rows = news_store.list_dataroma_snapshots(conn)
    items = [
        DigestDataromaItem(
            kind=row["kind"],
            investor_code=row["investor_code"],
            derived_summary=row.get("derived_summary"),
            source_url=row.get("source_url"),
            as_of=row["as_of"],
            last_checked_at=row.get("last_checked_at"),
            lag_note=DATAROMA_LAG_NOTE,
        )
        for row in rows
    ]
    as_of = items[0].as_of if items else None
    return DigestDataromaResponse(
        items=items,
        total=len(items),
        as_of=as_of,
        lag_note=DATAROMA_LAG_NOTE,
        generated_at=_now_iso(),
    )


def reap_stale_jobs(conn, *, now: datetime, stale_after: timedelta) -> list[str]:
    """Fail any digest-refresh job stuck ``running`` past ``stale_after``; return the reaped job ids."""
    cutoff = now - stale_after
    rows = conn.execute(
        "SELECT job_id, started_at FROM digest_refresh_jobs WHERE status = 'running'"
    ).fetchall()
    reaped: list[str] = []
    for row in rows:
        started_at = row["started_at"]
        if started_at is None:
            continue
        started = datetime.fromisoformat(started_at)
        if started >= cutoff:
            continue
        job_id = row["job_id"]
        news_store.update_refresh_job(
            conn,
            job_id,
            status="error",
            errors={"superseded_stale": "running job exceeded stale window"},
            ended_at=now.isoformat(),
        )
        reaped.append(job_id)
    return reaped


def _load_refresh_status(row: dict[str, Any]) -> DigestRefreshStatusResponse:
    sources = _loads_json(row.get("sources_json"), [])
    counts = _loads_json(row.get("counts_json"), {})
    errors = _loads_json(row.get("errors_json"), {})
    return DigestRefreshStatusResponse(
        job_id=row["job_id"],
        pipeline=row.get("pipeline") or "legacy",
        status=row["status"],
        sources=sources if isinstance(sources, list) else [],
        counts=counts if isinstance(counts, dict) else {},
        errors=errors if isinstance(errors, dict) else {},
        started_at=row.get("started_at"),
        ended_at=row.get("ended_at"),
        generated_at=_now_iso(),
    )


class DigestRefreshRunner:
    """Background runner for one digest refresh: claims the job, then runs each ingest stage."""

    def __init__(self, job_id: str):
        self.job_id = job_id

    def run(self) -> None:
        """Claim the job, run the ingest stages in order (persisting per-stage counts and errors), then mark it done."""
        counts: dict[str, JsonValue] = {}
        errors: dict[str, JsonValue] = {}
        with news_store.open_db() as conn:
            if not news_store.claim_refresh_job(conn, self.job_id):
                return
            try:
                row = news_store.get_refresh_job(conn, self.job_id)
                sources = _loads_json(row.get("sources_json") if row else None, [])
                stages = self._stages(sources if isinstance(sources, list) else [])
            except Exception as exc:  # noqa: BLE001
                news_store.update_refresh_job(
                    conn,
                    self.job_id,
                    status="error",
                    errors={"runner": str(exc)},
                )
                return
            for stage_name, stage_fn in stages:
                try:
                    counts[stage_name] = stage_fn(conn)
                except Exception as exc:  # noqa: BLE001
                    errors[stage_name] = str(exc)
                news_store.update_refresh_job(conn, self.job_id, counts=counts, errors=errors)
            news_store.update_refresh_job(
                conn,
                self.job_id,
                status="done",
                counts=counts,
                errors=errors,
            )

    def _stages(self, sources: list[str]) -> list[tuple[str, Callable[[Any], JsonValue]]]:
        from tradingagents.dataflows import (
            dataroma,
            sec13f,
            summarize,
            transcripts,
            wallet_crossref,
            youtube,
        )

        available: dict[str, Callable[[Any], JsonValue]] = {
            "youtube": youtube.ingest_channels,
            "transcripts": transcripts.fetch_pending_transcripts,
            "dataroma": lambda conn: {"produced": len(dataroma.refresh_dataroma(conn))},
            "dataroma_rss": dataroma.refresh_dataroma_activity,
            "sec13f": sec13f.refresh_sec13f,
            "summarize": summarize.summarize_pending,
            "cross_ref": wallet_crossref.rerun_cross_reference,
        }
        return [(source, available[source]) for source in sources if source in available]


@router.get("/digest/videos", response_model=DigestVideosResponse | LocalOnlyUnavailable)
async def list_digest_videos(
    request: Request,
    channel_id: str | None = None,
    wallet_relevant: bool | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> DigestVideosResponse | LocalOnlyUnavailable:
    """List digest videos (paged, optionally filtered by channel and wallet-relevance); unavailable in cloud mode."""
    unavailable = _cloud_unavailable()
    if unavailable is not None:
        return unavailable
    return await _run_blocking(
        request,
        lambda: _read_videos(channel_id, wallet_relevant, limit, offset),
    )


@router.get("/digest/analysts", response_model=DigestAnalystsResponse | LocalOnlyUnavailable)
async def list_digest_analysts(request: Request) -> DigestAnalystsResponse | LocalOnlyUnavailable:
    """List per-channel analyst views; unavailable in cloud mode."""
    unavailable = _cloud_unavailable()
    if unavailable is not None:
        return unavailable
    return await _run_blocking(request, _read_analysts)


@router.get("/digest/dataroma", response_model=DigestDataromaResponse | LocalOnlyUnavailable)
async def list_digest_dataroma(request: Request) -> DigestDataromaResponse | LocalOnlyUnavailable:
    """List derived Dataroma snapshots; unavailable in cloud mode."""
    unavailable = _cloud_unavailable()
    if unavailable is not None:
        return unavailable
    return await _run_blocking(request, _read_dataroma)


@router.post("/digest/refresh", response_model=DigestRefreshCreatedResponse | LocalOnlyUnavailable)
async def create_digest_refresh(request: Request) -> DigestRefreshCreatedResponse | LocalOnlyUnavailable:
    """Reap stale jobs, enqueue a new digest refresh, and dispatch its runner; 409 if one is already active."""
    unavailable = _cloud_unavailable()
    if unavailable is not None:
        return unavailable
    with news_store.open_db() as conn:
        reap_stale_jobs(conn, now=datetime.now(timezone.utc), stale_after=DIGEST_REFRESH_STALE_AFTER)
        try:
            job_id = news_store.create_refresh_job(
                conn,
                list(DEFAULT_REFRESH_SOURCES),
                pipeline="legacy",
            )
        except RefreshInProgressError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    executor = getattr(request.app.state, "digest_executor", None)
    if executor is None:
        from .main import _digest_executor as default_executor

        executor = default_executor
    executor.submit(DigestRefreshRunner(job_id).run)
    return DigestRefreshCreatedResponse(job_id=job_id, status="queued")


@router.post(
    "/digest/youtube/refresh",
    response_model=DigestRefreshCreatedResponse | LocalOnlyUnavailable,
)
async def create_youtube_refresh(
    request: Request,
) -> DigestRefreshCreatedResponse | LocalOnlyUnavailable:
    """Enqueue the YouTube/transcript/summarization pipeline independently."""
    unavailable = _cloud_unavailable()
    if unavailable is not None:
        return unavailable
    with news_store.open_db() as conn:
        reap_stale_jobs(conn, now=datetime.now(timezone.utc), stale_after=DIGEST_REFRESH_STALE_AFTER)
        try:
            job_id = news_store.create_refresh_job(
                conn,
                list(YOUTUBE_REFRESH_SOURCES),
                pipeline="youtube",
            )
        except RefreshInProgressError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    executor = getattr(request.app.state, "digest_executor", None)
    if executor is None:
        from .main import _digest_executor as default_executor

        executor = default_executor
    executor.submit(DigestRefreshRunner(job_id).run)
    return DigestRefreshCreatedResponse(job_id=job_id, status="queued")


@router.get(
    "/digest/refresh/{job_id}",
    response_model=DigestRefreshStatusResponse | LocalOnlyUnavailable,
)
async def get_digest_refresh(job_id: str) -> DigestRefreshStatusResponse | LocalOnlyUnavailable:
    """Return a digest-refresh job's status by id; 404 if unknown, unavailable in cloud mode."""
    unavailable = _cloud_unavailable()
    if unavailable is not None:
        return unavailable
    with news_store.open_db() as conn:
        row = news_store.get_refresh_job(conn, job_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Digest refresh job not found")
    return _load_refresh_status(row)


@router.post(
    "/digest/videos/{video_id}/resummarize",
    response_model=DigestVideoItem | LocalOnlyUnavailable,
)
async def resummarize_digest_video(
    request: Request, video_id: str
) -> DigestVideoItem | LocalOnlyUnavailable:
    """Re-run the LLM summary for one video; 409 if a re-summarise is already in flight for it."""
    unavailable = _cloud_unavailable()
    if unavailable is not None:
        return unavailable
    if video_id in _INFLIGHT_RESUMMARIZE:
        raise HTTPException(
            status_code=409,
            detail="A re-summarise is already in progress for this video",
        )
    _INFLIGHT_RESUMMARIZE.add(video_id)
    loop = asyncio.get_running_loop()
    future = _submit_blocking(request, lambda: _resummarize_video(video_id))
    future.add_done_callback(
        lambda _future: loop.call_soon_threadsafe(_INFLIGHT_RESUMMARIZE.discard, video_id)
    )
    item = await asyncio.wait_for(
        asyncio.shield(asyncio.wrap_future(future)),
        timeout=DIGEST_RESUMMARIZE_TIMEOUT_S,
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Video not found")
    return item
