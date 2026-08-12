from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from ...common.models import Product, ScrapeHistory, Tender, TenderAnalysis, TenderSource
from ...core.database import get_db

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)) -> dict[str, Any]:
    now = _now_utc()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_end = now + timedelta(days=7)

    total_tenders = db.query(Tender).count()
    today_tenders = db.query(Tender).filter(Tender.created_at >= today_start).count()
    # Count all open tenders (including those with no closing date set)
    active_tenders = db.query(Tender).filter(Tender.status == "open").count()
    closed_tenders = db.query(Tender).filter(Tender.status != "open").count()
    closing_today = db.query(Tender).filter(
        Tender.closing_date >= today_start,
        Tender.closing_date < today_start + timedelta(days=1),
        Tender.status == "open",
    ).count()
    closing_this_week = db.query(Tender).filter(
        Tender.closing_date >= now,
        Tender.closing_date <= week_end,
        Tender.status == "open",
    ).count()
    starred = db.query(Tender).filter(Tender.is_starred == True).count()

    inventory_count = db.query(Product).count()

    # AI stats
    total_analyses = db.query(TenderAnalysis).count()
    successful_analyses = db.query(TenderAnalysis).filter(TenderAnalysis.ai_success == True).count()
    ai_success_rate = round(successful_analyses / total_analyses * 100, 1) if total_analyses else 0.0
    # AI stats — handle both legacy (0.0–1.0) and Ollama (0–100) score scales
    high_match = db.query(TenderAnalysis).filter(
        (TenderAnalysis.suitability_score >= 70) | (TenderAnalysis.suitability_score >= 0.7)
    ).count()

    # Last scrape
    last_scrape = db.query(ScrapeHistory).order_by(ScrapeHistory.started_at.desc()).first()

    return {
        "total_tenders": total_tenders,
        "today_tenders": today_tenders,
        "active_tenders": active_tenders,
        "closed_tenders": closed_tenders,
        "closing_today": closing_today,
        "closing_this_week": closing_this_week,
        "starred_tenders": starred,
        "inventory_count": inventory_count,
        "high_match_tenders": high_match,
        "ai_success_rate": ai_success_rate,
        "total_analyses": total_analyses,
        "last_scrape_at": last_scrape.started_at.isoformat() if last_scrape else None,
        "last_scrape_status": last_scrape.status if last_scrape else None,
    }


@router.get("/trends")
def get_trends(months: int = 12, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Monthly tender counts for the past N months."""
    now = _now_utc()
    result = []
    for i in range(months - 1, -1, -1):
        month_start = (now.replace(day=1) - timedelta(days=i * 30)).replace(
            day=1, hour=0, minute=0, second=0, microsecond=0
        )
        if i == 0:
            month_end = now
        else:
            month_end = (month_start + timedelta(days=32)).replace(day=1)

        count = db.query(Tender).filter(
            Tender.created_at >= month_start,
            Tender.created_at < month_end,
        ).count()
        result.append({
            "month": month_start.strftime("%b %Y"),
            "count": count,
        })
    return {"trends": result}


@router.get("/distribution")
def get_distribution(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Tender distribution by source, state, department, status."""
    # By source
    source_rows = (
        db.query(TenderSource.name, func.count(Tender.id).label("count"))
        .join(Tender, Tender.source_id == TenderSource.id)
        .group_by(TenderSource.name)
        .all()
    )
    by_source = [{"name": r.name, "count": r.count} for r in source_rows]

    # By state
    state_rows = (
        db.query(Tender.state, func.count(Tender.id).label("count"))
        .filter(Tender.state.isnot(None))
        .group_by(Tender.state)
        .order_by(func.count(Tender.id).desc())
        .limit(15)
        .all()
    )
    by_state = [{"name": r.state, "count": r.count} for r in state_rows]

    # By department
    dept_rows = (
        db.query(Tender.department, func.count(Tender.id).label("count"))
        .filter(Tender.department.isnot(None))
        .group_by(Tender.department)
        .order_by(func.count(Tender.id).desc())
        .limit(10)
        .all()
    )
    by_department = [{"name": r.department, "count": r.count} for r in dept_rows]

    # By status
    status_rows = (
        db.query(Tender.status, func.count(Tender.id).label("count"))
        .group_by(Tender.status)
        .all()
    )
    by_status = [{"name": r.status or "unknown", "count": r.count} for r in status_rows]

    return {
        "by_source": by_source,
        "by_state": by_state,
        "by_department": by_department,
        "by_status": by_status,
    }


@router.get("/recent-activity")
def get_recent_activity(limit: int = 10, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Recent tenders and scrape runs."""
    recent_tenders = (
        db.query(Tender).order_by(Tender.created_at.desc()).limit(limit).all()
    )
    recent_scrapes = (
        db.query(ScrapeHistory).order_by(ScrapeHistory.started_at.desc()).limit(5).all()
    )
    return {
        "recent_tenders": [
            {
                "id": t.id,
                "title": t.title,
                "status": t.status,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in recent_tenders
        ],
        "recent_scrapes": [
            {
                "id": s.id,
                "source_id": s.source_id,
                "status": s.status,
                "tenders_new": s.tenders_new,
                "started_at": s.started_at.isoformat() if s.started_at else None,
            }
            for s in recent_scrapes
        ],
    }
