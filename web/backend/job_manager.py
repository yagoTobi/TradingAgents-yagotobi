from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field

from .models import AnalysisRequest, JobStatus


@dataclass
class Job:
    """In-memory handle for one analysis run: status, request, timing, decision/error, and its SSE event queue."""

    job_id: str
    status: str
    request: AnalysisRequest
    created_at: float
    completed_at: float | None = None
    decision: str | None = None
    error: str | None = None
    run_id: str | None = None  # storage layer run_id; set by worker on start
    _event_queue: asyncio.Queue = field(default_factory=asyncio.Queue)
    _loop: asyncio.AbstractEventLoop | None = field(default=None)
    cancelled: bool = False

    def to_status(self) -> JobStatus:
        """Project the job into a serialisable :class:`JobStatus` for API responses."""
        return JobStatus(
            job_id=self.job_id,
            status=self.status,
            ticker=self.request.ticker,
            analysis_date=self.request.analysis_date,
            created_at=self.created_at,
            completed_at=self.completed_at,
            decision=self.decision,
            error=self.error,
        )


class JobManager:
    """In-memory registry of :class:`Job` objects, keyed by ``job_id`` (one per process)."""

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}

    def create_job(self, request: AnalysisRequest, loop: asyncio.AbstractEventLoop) -> Job:
        """Create and register a queued job bound to ``loop``; return the new :class:`Job`."""
        job_id = str(uuid.uuid4())
        job = Job(
            job_id=job_id,
            status="queued",
            request=request,
            created_at=time.time(),
            _loop=loop,
        )
        self._jobs[job_id] = job
        return job

    def get_job(self, job_id: str) -> Job | None:
        """Return the job for ``job_id``, or ``None`` if unknown."""
        return self._jobs.get(job_id)

    def list_jobs(self) -> list[Job]:
        """Return every registered job in insertion order."""
        return list(self._jobs.values())

    def complete_job(self, job_id: str, decision: str) -> None:
        """Mark ``job_id`` completed and store its final ``decision`` (no-op if unknown)."""
        job = self._jobs.get(job_id)
        if job:
            job.status = "completed"
            job.completed_at = time.time()
            job.decision = decision

    def fail_job(self, job_id: str, error_msg: str) -> None:
        """Mark ``job_id`` errored and store ``error_msg`` (no-op if unknown)."""
        job = self._jobs.get(job_id)
        if job:
            job.status = "error"
            job.completed_at = time.time()
            job.error = error_msg

    def cancel_job(self, job_id: str) -> bool:
        """Flag a queued/running job for cooperative cancellation; return ``True`` iff it was flagged."""
        job = self._jobs.get(job_id)
        if not job:
            return False
        if job.status in ("completed", "error", "cancelled"):
            return False
        job.cancelled = True
        return True


job_manager = JobManager()
