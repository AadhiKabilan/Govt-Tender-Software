from fastapi import APIRouter

from .service import add_interval_scrape, list_jobs, remove_job, trigger_job

router = APIRouter(prefix="/scheduler", tags=["scheduler"])


@router.get("/jobs")
def get_jobs():
    return {"jobs": list_jobs()}


@router.post("/run/{job_id}")
def run_job(job_id: str):
    success = trigger_job(job_id)
    return {"triggered": success, "job_id": job_id}


@router.post("/interval")
def set_interval(hours: int = 6):
    result = add_interval_scrape(hours)
    return result


@router.delete("/jobs/{job_id}")
def delete_job(job_id: str):
    removed = remove_job(job_id)
    return {"removed": removed, "job_id": job_id}
