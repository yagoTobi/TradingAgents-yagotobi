from fastapi import APIRouter, HTTPException
from .models import JobStatus
from .job_manager import job_manager

router = APIRouter()


@router.get("/jobs", response_model=list[JobStatus])
async def list_jobs():
    return [j.to_status() for j in job_manager.list_jobs()]


@router.get("/jobs/{job_id}", response_model=JobStatus)
async def get_job(job_id: str):
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job.to_status()
