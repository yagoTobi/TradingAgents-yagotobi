from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from tradingagents.storage.store import get_store

from .analysis_models import ProgressResponse
from .analysis_worker import run_analysis_worker
from .job_manager import job_manager
from .models import ERROR_RESPONSES, AnalysisRequest, AnalysisResponse

router = APIRouter()

_TERMINAL_STATUSES = frozenset({"completed", "error", "interrupted", "cancelled"})

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
}


def _parse_progress(row: dict | None) -> dict | None:
    if not row:
        return None
    raw = row.get("progress_json")
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return None


def _terminal_sse_event(row: dict) -> dict | None:
    status = (row.get("status") or "").lower()
    if status not in _TERMINAL_STATUSES:
        return None
    snap = _parse_progress(row) or {}
    if status == "completed":
        decision = snap.get("decision") or row.get("rating_raw")
        return {"type": "analysis_complete", "payload": {"decision": decision}}
    # cancelled/interrupted/error share the frontend's single terminal 'error'
    # transition (the worker itself emits 'error' on cancel) -- no new SSE type.
    if status == "cancelled":
        message = "Analysis cancelled by user"
    elif status == "interrupted":
        message = "Analysis was interrupted before it finished"
    else:
        message = snap.get("errorMessage") or "Analysis failed"
    return {"type": "error", "payload": {"message": message, "status": status}}


@router.post("/analysis", response_model=AnalysisResponse, responses=ERROR_RESPONSES)
async def create_analysis(request: AnalysisRequest):
    """Accept an analysis request, register a queued job, dispatch the worker thread, and return the job id."""
    loop = asyncio.get_running_loop()
    job = job_manager.create_job(request, loop)

    from .main import executor
    executor.submit(run_analysis_worker, job)

    return AnalysisResponse(job_id=job.job_id, status="queued")


@router.post("/analysis/{job_id}/cancel", responses=ERROR_RESPONSES)
async def cancel_analysis(job_id: str):
    """Request cancellation of a job; 404 if it is unknown or already finished."""
    if not job_manager.cancel_job(job_id):
        raise HTTPException(status_code=404, detail="Job not found or already finished")
    return {"job_id": job_id, "status": "cancelling"}


@router.get(
    "/analysis/{job_id}/progress",
    response_model=ProgressResponse,
    responses=ERROR_RESPONSES,
)
async def analysis_progress(job_id: str):
    """Return the latest progress snapshot for a job, resolved from memory or the DB row."""
    store = get_store()
    job = job_manager.get_job(job_id)
    # When this replica owns the job its in-memory status is authoritative; the
    # worker mirrors the running snapshot to the DB (throttled), so the freshest
    # snapshot lives on the row keyed by the job's run_id.
    if job is not None:
        row = store.get_run(job.run_id) if job.run_id else None
        return {
            "job_id": job_id,
            "status": job.status,
            "snapshot": _parse_progress(row),
            "progress_updated_at": row.get("progress_updated_at") if row else None,
        }

    # Absent from memory (backend restart / cross-replica miss): the DB row is
    # authoritative, resolved by its job_id column.
    row = store.get_run_by_job_id(job_id)
    if not row:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "job_id": job_id,
        "status": row.get("status"),
        "snapshot": _parse_progress(row),
        "progress_updated_at": row.get("progress_updated_at"),
    }


@router.get("/analysis/{job_id}/stream")
async def stream_analysis(job_id: str):
    """Stream the job's live SSE events; replay a terminal run as a single event when the job is not in memory."""
    # Cloud deploy: JobManager is per-replica in-memory. Browser must hit the
    # same Fargate task that owns the job. ALB sticky-cookie target group
    # (TA_STICKY) handles pinning; CloudFront forwards TA_STICKY/AWSALB on
    # /api/* via the api-no-cache cache policy.
    job = job_manager.get_job(job_id)
    if not job:
        # Not owned by this replica (restart / cross-replica miss). Consult the
        # DB before 404-ing: a terminal run replays as one SSE event + stream_end
        # so a late-joining browser rehydrates via /progress instead of erroring.
        row = get_store().get_run_by_job_id(job_id)
        if not row:
            raise HTTPException(status_code=404, detail="Job not found")
        terminal = _terminal_sse_event(row)

        async def replay_generator():
            if terminal is not None:
                yield f"data: {json.dumps(terminal)}\n\n"
            yield f"data: {json.dumps({'type': 'stream_end', 'payload': {}})}\n\n"

        return StreamingResponse(
            replay_generator(),
            media_type="text/event-stream",
            headers=_SSE_HEADERS,
        )

    async def event_generator():
        keepalive_interval = 15
        while True:
            try:
                raw = await asyncio.wait_for(job._event_queue.get(), timeout=keepalive_interval)
                yield f"data: {raw}\n\n"
                event = json.loads(raw)
                if event.get("type") == "stream_end":
                    break
            except asyncio.TimeoutError:
                yield ": ping\n\n"
            except Exception:
                break

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )
