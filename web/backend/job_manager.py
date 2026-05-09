from __future__ import annotations
import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

from .models import AnalysisRequest, JobStatus


@dataclass
class Job:
    job_id: str
    status: str
    request: AnalysisRequest
    created_at: float
    completed_at: Optional[float] = None
    decision: Optional[str] = None
    error: Optional[str] = None
    run_id: Optional[str] = None  # storage layer run_id; set by worker on start
    _event_queue: asyncio.Queue = field(default_factory=asyncio.Queue)
    _loop: Optional[asyncio.AbstractEventLoop] = field(default=None)
    cancelled: bool = False

    def to_status(self) -> JobStatus:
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
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}

    def create_job(self, request: AnalysisRequest, loop: asyncio.AbstractEventLoop) -> Job:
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

    def get_job(self, job_id: str) -> Optional[Job]:
        return self._jobs.get(job_id)

    def list_jobs(self) -> list[Job]:
        return list(self._jobs.values())

    def complete_job(self, job_id: str, decision: str) -> None:
        job = self._jobs.get(job_id)
        if job:
            job.status = "completed"
            job.completed_at = time.time()
            job.decision = decision

    def fail_job(self, job_id: str, error_msg: str) -> None:
        job = self._jobs.get(job_id)
        if job:
            job.status = "error"
            job.completed_at = time.time()
            job.error = error_msg

    def cancel_job(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if not job:
            return False
        if job.status in ("completed", "error", "cancelled"):
            return False
        job.cancelled = True
        return True


job_manager = JobManager()
