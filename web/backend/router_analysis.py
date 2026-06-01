from __future__ import annotations
import asyncio
import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from .models import AnalysisRequest, AnalysisResponse, JobStatus
from .job_manager import job_manager
from .analysis_worker import run_analysis_worker

router = APIRouter()


@router.post("/analysis", response_model=AnalysisResponse)
async def create_analysis(request: AnalysisRequest):
    loop = asyncio.get_running_loop()
    job = job_manager.create_job(request, loop)

    from .main import executor
    executor.submit(run_analysis_worker, job)

    return AnalysisResponse(job_id=job.job_id, status="queued")


@router.post("/analysis/{job_id}/cancel")
async def cancel_analysis(job_id: str):
    if not job_manager.cancel_job(job_id):
        raise HTTPException(status_code=404, detail="Job not found or already finished")
    return {"job_id": job_id, "status": "cancelling"}


@router.get("/analysis/{job_id}/stream")
async def stream_analysis(job_id: str):
    # Cloud deploy: JobManager is per-replica in-memory. Browser must hit the
    # same Fargate task that owns the job. ALB sticky-cookie target group
    # (TA_STICKY) handles pinning; CloudFront forwards TA_STICKY/AWSALB on
    # /api/* via the api-no-cache cache policy.
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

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
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
