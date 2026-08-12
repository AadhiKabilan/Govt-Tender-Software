"""
Scrapers API — manual scrape triggers, portal management, scrape history.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ...common.models import ScrapeHistory, TenderSource
from ...core.database import get_db
from .registry import list_portals
from .service import run_scraper, cancel_scraper, get_active_scrapers, run_batch_scrape

router = APIRouter(prefix="/scrapers", tags=["scrapers"])


# ---------------------------------------------------------------------------
# Tender Source CRUD Schemas
# ---------------------------------------------------------------------------
class TenderSourceCreate(BaseModel):
    name: str
    url: str
    portal_key: str
    description: str | None = None
    is_active: bool = True


class TenderSourceUpdate(BaseModel):
    name: str | None = None
    url: str | None = None
    description: str | None = None
    is_active: bool | None = None


class TenderSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    url: str
    portal_key: str
    description: str | None = None
    is_active: bool
    last_scraped_at: datetime | None = None
    total_scraped: int = 0
    created_at: datetime | None = None


# ---------------------------------------------------------------------------
# Tender Source CRUD Routes
# ---------------------------------------------------------------------------
@router.get("/sources", response_model=list[TenderSourceResponse])
def list_sources(db: Session = Depends(get_db)):
    sources = db.query(TenderSource).all()
    return [
        TenderSourceResponse(
            id=s.id,
            name=s.name,
            url=s.url,
            portal_key=s.portal_key,
            description=s.description,
            is_active=s.is_active,
            last_scraped_at=s.last_scraped_at,
            total_scraped=s.total_scraped or 0,
            created_at=s.created_at,
        )
        for s in sources
    ]


@router.post("/sources", response_model=TenderSourceResponse, status_code=201)
def create_source(payload: TenderSourceCreate, db: Session = Depends(get_db)):
    """Add a new tender source/portal URL manually."""
    # Check for duplicate portal_key
    existing = db.query(TenderSource).filter(TenderSource.portal_key == payload.portal_key).first()
    if existing:
        raise HTTPException(status_code=409, detail="Portal key already exists")

    source = TenderSource(**payload.model_dump())
    db.add(source)
    db.commit()
    db.refresh(source)
    return TenderSourceResponse(
        id=source.id,
        name=source.name,
        url=source.url,
        portal_key=source.portal_key,
        description=source.description,
        is_active=source.is_active,
        last_scraped_at=source.last_scraped_at,
        total_scraped=source.total_scraped or 0,
        created_at=source.created_at,
    )


@router.put("/sources/{source_id}", response_model=TenderSourceResponse)
def update_source(source_id: int, payload: TenderSourceUpdate, db: Session = Depends(get_db)):
    """Update tender source details (URL, name, active status)."""
    source = db.query(TenderSource).filter(TenderSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Tender source not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(source, field, value)

    db.commit()
    db.refresh(source)
    return TenderSourceResponse(
        id=source.id,
        name=source.name,
        url=source.url,
        portal_key=source.portal_key,
        description=source.description,
        is_active=source.is_active,
        last_scraped_at=source.last_scraped_at,
        total_scraped=source.total_scraped or 0,
        created_at=source.created_at,
    )


@router.delete("/sources/{source_id}")
def delete_source(source_id: int, db: Session = Depends(get_db)):
    """Delete a tender source."""
    source = db.query(TenderSource).filter(TenderSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Tender source not found")

    db.delete(source)
    db.commit()
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Portals & History
# ---------------------------------------------------------------------------
@router.get("/portals")
def list_all_portals():
    """List all registered scraper portals."""
    return {"portals": list_portals()}


@router.get("/history")
def get_scrape_history(limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    history = (
        db.query(ScrapeHistory)
        .order_by(ScrapeHistory.started_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": h.id,
            "source_id": h.source_id,
            "portal_key": h.source.portal_key if h.source else "",
            "portal_name": h.source.name if h.source else "All Portals",
            "status": h.status,
            "tenders_found": h.tenders_found,
            "tenders_new": h.tenders_new,
            "trigger": h.trigger,
            "started_at": h.started_at.isoformat() if h.started_at else None,
            "completed_at": h.completed_at.isoformat() if h.completed_at else None,
            "error_message": h.error_message,
        }
        for h in history
    ]


@router.post("/run")
def run_scrape(
    background_tasks: BackgroundTasks,
    portal: str | None = Query(default=None, description="Portal key (gem, cppp, tamilnadu, puducherry) or None for all"),
    keyword: str = Query(default=""),
    max_pages: int = Query(default=3, ge=1, le=20),
    db: Session = Depends(get_db),
):
    """Trigger a manual scrape in the background."""
    def _run():
        from ...core.database import SessionLocal
        _db = SessionLocal()
        try:
            run_scraper(_db, portal_key=portal, keyword=keyword, max_pages=max_pages, trigger="manual")
        finally:
            _db.close()

    background_tasks.add_task(_run)
    return {
        "status": "started",
        "portal": portal or "all",
        "keyword": keyword,
        "max_pages": max_pages,
    }


@router.post("/run/sync")
def run_scrape_sync(
    portal: str | None = Query(default=None),
    keyword: str = Query(default=""),
    max_pages: int = Query(default=2, ge=1, le=10),
    db: Session = Depends(get_db),
):
    """Synchronous scrape — waits for results (use for testing/small runs)."""
    result = run_scraper(db, portal_key=portal, keyword=keyword, max_pages=max_pages, trigger="manual")
    return result


@router.post("/cancel")
def stop_scrape(portal: str | None = Query(default=None)):
    """Gracefully cancel an active scrape."""
    cancel_scraper(portal)
    return {"status": "cancelling", "portal": portal or "all"}


@router.get("/status")
def get_status():
    """Return list of actively running portal scrapers."""
    return {"active": get_active_scrapers()}


@router.post("/batch")
def run_batch_scrape_endpoint(
    background_tasks: BackgroundTasks,
    portal: str = Query(default="gem", description="Portal key (default gem)"),
    max_pages: int = Query(default=2, ge=1, le=10),
    delay_seconds: float = Query(default=3.0, ge=1.0, le=10.0),
    db: Session = Depends(get_db),
):
    """Trigger automated batch scanning based on manufacturers and manufactured products."""
    def _run():
        from ...core.database import SessionLocal
        _db = SessionLocal()
        try:
            run_batch_scrape(_db, portal_key=portal, max_pages_per_product=max_pages, delay_seconds=delay_seconds, trigger="batch")
        finally:
            _db.close()

    background_tasks.add_task(_run)
    return {
        "status": "started",
        "mode": "batch",
        "portal": portal,
        "max_pages_per_product": max_pages,
        "delay_seconds": delay_seconds,
    }


@router.post("/batch/sync")
def run_batch_scrape_sync_endpoint(
    portal: str = Query(default="gem", description="Portal key (default gem)"),
    max_pages: int = Query(default=2, ge=1, le=10),
    delay_seconds: float = Query(default=3.0, ge=1.0, le=10.0),
    db: Session = Depends(get_db),
):
    """Synchronous automated batch scanning — returns structured summary JSON."""
    result = run_batch_scrape(
        db,
        portal_key=portal,
        max_pages_per_product=max_pages,
        delay_seconds=delay_seconds,
        trigger="batch",
    )
    return result