"""
APScheduler service — manages background jobs for scraping and analysis.
"""
from __future__ import annotations

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from ...core.config import settings
from ...core.logging_config import get_logger

logger = get_logger(__name__)

_scheduler: BackgroundScheduler | None = None


def get_scheduler() -> BackgroundScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = BackgroundScheduler(timezone="Asia/Kolkata")
    return _scheduler


def start_scheduler() -> None:
    sched = get_scheduler()
    if not sched.running and settings.scheduler_enabled:
        sched.start()
        logger.info("scheduler_started")
        # Add default daily scrape job
        _add_daily_scrape()


def stop_scheduler() -> None:
    sched = get_scheduler()
    if sched.running:
        sched.shutdown(wait=False)
        logger.info("scheduler_stopped")


def _add_daily_scrape() -> None:
    sched = get_scheduler()
    job_id = "daily_scrape"
    if sched.get_job(job_id):
        return
    sched.add_job(
        _run_scrape_job,
        CronTrigger(hour=settings.scheduler_daily_hour, minute=settings.scheduler_daily_minute),
        id=job_id,
        name="Daily Tender Scrape",
        replace_existing=True,
    )
    logger.info("daily_scrape_job_added", hour=settings.scheduler_daily_hour)


def _run_scrape_job() -> None:
    from ...core.database import SessionLocal
    from ..scrapers.service import run_scraper
    logger.info("scheduled_scrape_started")
    db = SessionLocal()
    try:
        result = run_scraper(db, trigger="scheduled")
        logger.info("scheduled_scrape_complete", result=result)
    except Exception as exc:
        logger.error("scheduled_scrape_error", error=str(exc))
    finally:
        db.close()


def add_interval_scrape(hours: int, job_id: str = "interval_scrape") -> dict:
    sched = get_scheduler()
    sched.add_job(
        _run_scrape_job,
        IntervalTrigger(hours=hours),
        id=job_id,
        name=f"Scrape every {hours}h",
        replace_existing=True,
    )
    logger.info("interval_scrape_added", hours=hours)
    return {"job_id": job_id, "hours": hours}


def remove_job(job_id: str) -> bool:
    sched = get_scheduler()
    job = sched.get_job(job_id)
    if job:
        sched.remove_job(job_id)
        return True
    return False


def list_jobs() -> list[dict]:
    sched = get_scheduler()
    jobs = []
    for job in sched.get_jobs():
        jobs.append({
            "id": job.id,
            "name": job.name,
            "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
        })
    return jobs


def trigger_job(job_id: str) -> bool:
    sched = get_scheduler()
    job = sched.get_job(job_id)
    if job:
        job.modify(next_run_time=None)
        sched.wakeup()
        return True
    return False
