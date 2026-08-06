from fastapi import APIRouter, HTTPException

from tradingagents.storage.store import get_store

from .job_manager import job_manager
from .models import JobStatus

router = APIRouter()


def _row_to_status(row: dict, job_id: str) -> JobStatus:
    completed_at = row.get("completed_at")
    return JobStatus(
        job_id=job_id,
        status=row.get("status") or "unknown",
        ticker=row.get("ticker") or "",
        analysis_date=row.get("trade_date") or "",
        created_at=float(row.get("started_at") or 0.0),
        completed_at=float(completed_at) if completed_at is not None else None,
        decision=row.get("rating_raw"),
        error=None,
    )


@router.get("/jobs", response_model=list[JobStatus])
async def list_jobs():
    """Return the status of every in-memory job on this replica."""
    return [j.to_status() for j in job_manager.list_jobs()]


@router.get("/jobs/{job_id}", response_model=JobStatus)
async def get_job(job_id: str):
    """Return one job's status, falling back to the DB row when it is not in memory; 404 if unknown."""
    job = job_manager.get_job(job_id)
    if job:
        return job.to_status()
    # Fall back to the DB so a restarted backend (empty JobManager) or a
    # cross-replica miss still resolves a known run instead of 404-ing.
    row = get_store().get_run_by_job_id(job_id)
    if not row:
        raise HTTPException(status_code=404, detail="Job not found")
    return _row_to_status(row, job_id)
