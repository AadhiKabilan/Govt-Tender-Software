"""
Tenders API — full CRUD, filtering, pagination, starred, export.
"""
from __future__ import annotations

import csv
import io
import json
import os
import shutil
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from ...common.models import Inventory, Manufacturer, Product, Tender, TenderAnalysis, TenderSource, TenderDocument
from ...core.database import get_db, SessionLocal
from ...core.config import settings
from ...core.exceptions import NotFoundError
from ...core.logging_config import get_logger
from ..inventory.service import InventoryMatchingService
from .service import TenderAnalysisService
from .auto_scan import AutoScanService

router = APIRouter(prefix="/tenders", tags=["tenders"])
logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------
class TenderCreateRequest(BaseModel):
    source_id: int
    external_id: str
    title: str
    description: str | None = None
    department: str | None = None
    state: str | None = None
    category: str | None = None
    tender_url: str
    emd_amount: float | None = None
    estimated_value: float | None = None
    publication_date: datetime | None = None
    closing_date: datetime | None = None
    status: str = "open"


class TenderUpdateRequest(TenderCreateRequest):
    pass


class TenderAnalysisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tender_id: int
    summary: str | None = None
    matching_products: list[str] = []
    missing_products: list[str] = []
    eligibility: str | None = None
    required_certificates: list[str] = []
    suitability_score: float | None = None
    risk_level: str | None = None
    risk_analysis: str | None = None
    recommendation: str | None = None
    ai_success: bool = False
    model_used: str | None = None
    manual_notes: str | None = None
    user_score: float | None = None
    keyword_matches: list[str] = []

class ManualAnalysisRequest(BaseModel):
    manual_notes: str | None = None
    user_score: float | None = None


class TenderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_id: int
    external_id: str
    bid_number: str | None = None
    title: str
    description: str | None = None
    department: str | None = None
    ministry: str | None = None
    state: str | None = None
    category: str | None = None
    quantity: int | None = None
    tender_url: str
    emd_amount: float | None = None
    estimated_value: float | None = None
    publication_date: datetime | None = None
    closing_date: datetime | None = None
    end_date: datetime | None = None
    status: str | None = None
    is_starred: bool = False
    is_new: bool = True
    created_at: datetime | None = None
    source_name: str | None = None
    local_document_path: str | None = None
    analysis: TenderAnalysisResponse | None = None


class PaginatedTenders(BaseModel):
    items: list[TenderResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _build_analysis_response(analysis: TenderAnalysis | None) -> TenderAnalysisResponse | None:
    if not analysis:
        return None

    def _parse_list(field: str | None) -> list[str]:
        if not field:
            return []
        try:
            result = json.loads(field)
            return result if isinstance(result, list) else []
        except Exception:
            return [s.strip() for s in field.split(",") if s.strip()]

    return TenderAnalysisResponse(
        id=analysis.id,
        tender_id=analysis.tender_id,
        summary=analysis.summary,
        matching_products=_parse_list(analysis.matching_products),
        missing_products=_parse_list(analysis.missing_products),
        eligibility=analysis.eligibility,
        required_certificates=_parse_list(analysis.required_certificates),
        suitability_score=analysis.suitability_score,
        risk_level=analysis.risk_level,
        risk_analysis=analysis.risk_analysis,
        recommendation=analysis.recommendation,
        ai_success=analysis.ai_success or False,
        model_used=analysis.model_used,
        manual_notes=analysis.manual_notes,
        user_score=analysis.user_score,
        keyword_matches=_parse_list(getattr(analysis, 'keyword_matches', None)),
    )


def _to_tender_response(tender: Tender) -> TenderResponse:
    source_name = tender.source.name if tender.source else None
    return TenderResponse(
        id=tender.id,
        source_id=tender.source_id,
        external_id=tender.external_id,
        bid_number=getattr(tender, "bid_number", None) or tender.external_id,
        title=tender.title,
        description=tender.description,
        department=tender.department,
        ministry=getattr(tender, "ministry", None),
        state=tender.state,
        category=tender.category,
        quantity=getattr(tender, "quantity", None),
        tender_url=tender.tender_url,
        emd_amount=tender.emd_amount,
        estimated_value=tender.estimated_value,
        publication_date=tender.publication_date,
        closing_date=tender.closing_date or getattr(tender, "end_date", None),
        end_date=getattr(tender, "end_date", None) or tender.closing_date,
        status=tender.status,
        is_starred=tender.is_starred or False,
        is_new=tender.is_new if tender.is_new is not None else True,
        created_at=tender.created_at,
        source_name=source_name,
        local_document_path=tender.local_document_path,
        analysis=_build_analysis_response(tender.analysis),
    )


def _query_tenders(db: Session):
    return db.query(Tender).options(
        joinedload(Tender.source),
        joinedload(Tender.analysis),
    )


# ---------------------------------------------------------------------------
# List / filter tenders
# ---------------------------------------------------------------------------
@router.get("", response_model=PaginatedTenders)
def list_tenders(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    status: str | None = None,
    source: str | None = None,
    state: str | None = None,
    department: str | None = None,
    category: str | None = None,
    keyword: str | None = None,
    is_starred: bool | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    closing_date_from: datetime | None = None,
    closing_date_to: datetime | None = None,
    scraped_date_from: datetime | None = None,
    scraped_date_to: datetime | None = None,
    manufacturer_id: int | None = None,
    product_id: int | None = None,
    sort_by: Literal["created_at", "closing_date", "final_end_date_sort", "title", "suitability_score"] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
    db: Session = Depends(get_db),
) -> PaginatedTenders:
    q = _query_tenders(db)

    if status:
        if status.lower() in ("active", "open"):
            q = q.filter(Tender.status.in_(["open", "active"]))
        elif status.lower() == "closed":
            q = q.filter(Tender.status == "closed")
        else:
            q = q.filter(Tender.status == status)
    if state:
        q = q.filter(Tender.state.ilike(f"%{state}%"))
    if department:
        q = q.filter(Tender.department.ilike(f"%{department}%"))
    if category:
        q = q.filter(Tender.category.ilike(f"%{category}%"))
    if keyword:
        kw = f"%{keyword}%"
        q = q.filter(
            (Tender.title.ilike(kw))
            | (Tender.description.ilike(kw))
            | (Tender.department.ilike(kw))
        )
    if is_starred is not None:
        q = q.filter(Tender.is_starred == is_starred)
    if date_from:
        q = q.filter(Tender.created_at >= date_from)
    if date_to:
        q = q.filter(Tender.created_at <= date_to)
    if scraped_date_from:
        q = q.filter(Tender.created_at >= scraped_date_from)
    if scraped_date_to:
        q = q.filter(Tender.created_at <= scraped_date_to)
    if closing_date_from:
        q = q.filter((Tender.closing_date >= closing_date_from) | (Tender.end_date >= closing_date_from))
    if closing_date_to:
        q = q.filter((Tender.closing_date <= closing_date_to) | (Tender.end_date <= closing_date_to))
    if manufacturer_id:
        m_products = db.query(Product).filter(Product.manufacturer_id == manufacturer_id).all()
        m_names = [p.name.strip() for p in m_products if p.name and p.name.strip()]
        m_ids = [p.id for p in m_products]
        from sqlalchemy import or_
        filters = [Tender.manufacturer_id == manufacturer_id]
        if m_ids:
            filters.append(Tender.product_id.in_(m_ids))
        for nm in m_names:
            filters.append(Tender.title.ilike(f"%{nm}%"))
            filters.append(Tender.description.ilike(f"%{nm}%"))
            filters.append(Tender.category.ilike(f"%{nm}%"))
        q = q.filter(or_(*filters))
    if product_id:
        from sqlalchemy import or_
        filters = [Tender.product_id == product_id]
        product = db.query(Product).filter(Product.id == product_id).first()
        if product and product.name:
            nm = product.name.strip()
            filters.extend([
                Tender.title.ilike(f"%{nm}%"),
                Tender.description.ilike(f"%{nm}%"),
                Tender.category.ilike(f"%{nm}%"),
            ])
        q = q.filter(or_(*filters))
    if source:
        q = q.join(TenderSource).filter(TenderSource.name.ilike(f"%{source}%"))

    # Sorting
    if sort_by == "suitability_score":
        q = q.outerjoin(TenderAnalysis)
        sort_col = TenderAnalysis.suitability_score
    elif sort_by in ("closing_date", "final_end_date_sort"):
        sort_col = func.coalesce(Tender.end_date, Tender.closing_date)
    elif sort_by == "title":
        sort_col = Tender.title
    else:
        sort_col = Tender.created_at

    q = q.order_by(sort_col.desc() if sort_order == "desc" else sort_col.asc())

    total = q.count()
    items = q.offset((page - 1) * page_size).limit(page_size).all()

    return PaginatedTenders(
        items=[_to_tender_response(t) for t in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, -(-total // page_size)),
    )


# ---------------------------------------------------------------------------
# Special filters
# ---------------------------------------------------------------------------
@router.get("/today", response_model=list[TenderResponse])
def get_todays_tenders(db: Session = Depends(get_db)):
    now = _now_utc()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    items = _query_tenders(db).filter(Tender.created_at >= today_start).all()
    return [_to_tender_response(t) for t in items]


@router.get("/closing-today", response_model=list[TenderResponse])
def get_closing_today(db: Session = Depends(get_db)):
    now = _now_utc()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow = today_start + timedelta(days=1)
    items = _query_tenders(db).filter(
        Tender.closing_date >= today_start,
        Tender.closing_date < tomorrow,
        Tender.status == "open",
    ).all()
    return [_to_tender_response(t) for t in items]


@router.get("/closing-this-week", response_model=list[TenderResponse])
def get_closing_this_week(db: Session = Depends(get_db)):
    now = _now_utc()
    week_end = now + timedelta(days=7)
    items = _query_tenders(db).filter(
        Tender.closing_date >= now,
        Tender.closing_date <= week_end,
        Tender.status == "open",
    ).all()
    return [_to_tender_response(t) for t in items]


@router.get("/starred", response_model=list[TenderResponse])
def get_starred(db: Session = Depends(get_db)):
    items = _query_tenders(db).filter(Tender.is_starred == True).all()
    return [_to_tender_response(t) for t in items]


@router.get("/recent", response_model=list[TenderResponse])
def get_recent(limit: int = Query(10, ge=1, le=50), db: Session = Depends(get_db)):
    items = _query_tenders(db).order_by(Tender.created_at.desc()).limit(limit).all()
    return [_to_tender_response(t) for t in items]



# ---------------------------------------------------------------------------
# Ollama Analysis Routes  (must be declared BEFORE /{tender_id} to avoid 422)
# ---------------------------------------------------------------------------
@router.get("/analyzed")
def get_analyzed_tenders(limit: int = Query(5, ge=1, le=20), db: Session = Depends(get_db)):
    """
    Return the most recent tenders analyzed by Ollama.
    Includes: title, compatibility_percentage, matched_items, gap_analysis.
    """
    rows = (
        db.query(TenderAnalysis)
        .filter(TenderAnalysis.ai_success == True)  # noqa: E712
        .order_by(TenderAnalysis.updated_at.desc())
        .limit(limit)
        .all()
    )
    result = []
    for ta in rows:
        tender = db.query(Tender).filter(Tender.id == ta.tender_id).first()
        matched = []
        try:
            matched = json.loads(ta.matching_products or "[]")
        except (json.JSONDecodeError, TypeError):
            pass
        result.append({
            "tender_id": ta.tender_id,
            "title": tender.title if tender else "Unknown",
            "source_portal": tender.source.portal_key if tender and tender.source else "",
            "compatibility_percentage": ta.suitability_score or 0,
            "matched_items": matched,
            "gap_analysis": ta.risk_analysis or "",
            "model_used": ta.model_used or "",
            "analyzed_at": ta.updated_at.isoformat() if ta.updated_at else (ta.created_at.isoformat() if ta.created_at else None),
            "tender_url": tender.tender_url if tender else "",
        })
    return result


@router.post("/analyze-ollama")
def run_ollama_analysis(
    background_tasks: BackgroundTasks,
    manufacturer_ids: list[int] = Query(default=[]),
    db: Session = Depends(get_db),
):
    """
    Trigger background Ollama analysis for top 5 tenders with extracted PDF text.
    Optionally filter by manufacturer_ids to match relevant products.
    """
    from .ollama import analyze_tenders_with_ollama

    def _bg():
        from ...core.database import SessionLocal as SL
        _db = SL()
        try:
            analyze_tenders_with_ollama(_db, manufacturer_ids=manufacturer_ids or None)
        finally:
            _db.close()

    background_tasks.add_task(_bg)
    return {
        "status": "started",
        "message": "Ollama analysis queued for top 5 tenders with PDF text.",
        "manufacturer_ids": manufacturer_ids,
    }


# ---------------------------------------------------------------------------
# Auto-Scan All Products
# ---------------------------------------------------------------------------
class AutoScanStartRequest(BaseModel):
    manufacturer_ids: list[int] | None = None
    max_pages: int | None = None
    max_pages_per_product: int | None = None


class BulkDeleteRequest(BaseModel):
    tender_ids: list[int]


@router.post("/auto-scan/start")
def start_auto_scan(
    payload: AutoScanStartRequest | None = None,
    db: Session = Depends(get_db),
):
    """
    Trigger full product catalog GeM auto-scan in background worker thread (non-blocking).
    Optionally filter by manufacturer_ids and max_pages.
    """
    manufacturer_ids = payload.manufacturer_ids if payload else None
    max_pages_val = (
        payload.max_pages if (payload and payload.max_pages is not None)
        else (payload.max_pages_per_product if payload else None)
    )

    current_status = AutoScanService.mark_starting()

    def _worker():
        from ...core.database import SessionLocal
        _db = SessionLocal()
        try:
            AutoScanService.run_full_catalog_scan(
                _db,
                manufacturer_ids=manufacturer_ids,
                max_pages_per_product=max_pages_val,
            )
        finally:
            _db.close()

    import threading
    threading.Thread(target=_worker, daemon=True).start()
    return {
        "status": "started",
        "message": "Auto-scan started in background thread",
        "current_status": current_status,
    }


@router.get("/auto-scan/status")
def get_auto_scan_status():
    """
    Returns current scan progress and status.
    """
    return AutoScanService.get_status()


@router.post("/auto-scan/stop")
def stop_auto_scan():
    """
    Requests stopping the current auto-scan.
    """
    return AutoScanService.stop_scan()


@router.get("/auto-scan/history")
def get_auto_scan_history(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    """
    Returns recent auto-scan history logs sorted by start_time descending.
    """
    from ...common.models import ScanHistory
    logs = db.query(ScanHistory).order_by(ScanHistory.start_time.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "start_time": l.start_time.isoformat() if l.start_time else None,
            "end_time": l.end_time.isoformat() if l.end_time else None,
            "status": l.status,
            "pages_scanned": l.pages_scanned,
            "total_products_scanned": l.total_products_scanned,
            "tenders_found_count": l.tenders_found_count,
            "scanned_by_manufacturer": l.scanned_by_manufacturer or "All",
            "error_message": l.error_message,
        }
        for l in logs
    ]


@router.delete("/bulk")
@router.post("/bulk")
@router.post("/bulk-delete")
def bulk_delete_tenders(payload: BulkDeleteRequest, db: Session = Depends(get_db)):
    """
    Bulk delete tenders by ID list.
    """
    if not payload.tender_ids:
        return {"deleted": 0, "message": "No tender IDs provided"}
    tenders = db.query(Tender).filter(Tender.id.in_(payload.tender_ids)).all()
    count = len(tenders)
    for t in tenders:
        db.delete(t)
    db.commit()
    return {"deleted": count, "message": f"Successfully deleted {count} tenders"}


@router.post("/cleanup-expired")
def cleanup_expired_tenders_endpoint(db: Session = Depends(get_db)):
    """
    Automatically deletes tenders from DB if end_date/closing_date passed >3 days ago.
    """
    from .auto_scan import cleanup_expired_tenders
    count = cleanup_expired_tenders(db)
    return {"deleted": count, "message": f"Cleaned up {count} expired tenders"}


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------
@router.get("/{tender_id}", response_model=TenderResponse)
def get_tender(tender_id: int, db: Session = Depends(get_db)):
    tender = _query_tenders(db).filter(Tender.id == tender_id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    # Mark as not new when viewed
    if tender.is_new:
        tender.is_new = False
        db.commit()
    return _to_tender_response(tender)


@router.post("", response_model=TenderResponse, status_code=201)
def create_tender(payload: TenderCreateRequest, db: Session = Depends(get_db)):
    source = db.query(TenderSource).filter(TenderSource.id == payload.source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Tender source not found")

    existing = db.query(Tender).filter(Tender.external_id == payload.external_id).first()
    if existing:
        raise HTTPException(status_code=409, detail="Tender with this external_id already exists")

    tender = Tender(**payload.model_dump())
    db.add(tender)
    db.commit()
    db.refresh(tender)
    return _to_tender_response(_query_tenders(db).filter(Tender.id == tender.id).first())


@router.put("/{tender_id}", response_model=TenderResponse)
def update_tender(tender_id: int, payload: TenderUpdateRequest, db: Session = Depends(get_db)):
    tender = db.query(Tender).filter(Tender.id == tender_id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(tender, field, value)
    db.commit()
    return _to_tender_response(_query_tenders(db).filter(Tender.id == tender_id).first())


@router.patch("/{tender_id}/star")
def toggle_star(tender_id: int, db: Session = Depends(get_db)):
    tender = db.query(Tender).filter(Tender.id == tender_id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    tender.is_starred = not tender.is_starred
    db.commit()
    return {"is_starred": tender.is_starred}


@router.delete("/{tender_id}")
def delete_tender(tender_id: int, db: Session = Depends(get_db)):
    tender = db.query(Tender).filter(Tender.id == tender_id).first()
    if tender:
        if tender.local_document_path and os.path.exists(tender.local_document_path):
            try:
                os.remove(tender.local_document_path)
            except Exception as e:
                logger.error("failed_to_delete_pdf", error=str(e))
        db.delete(tender)
        db.commit()
    return {"status": "ok"}


@router.delete("")
def delete_all_tenders(db: Session = Depends(get_db)):
    db.query(TenderDocument).delete(synchronize_session=False)
    db.query(TenderAnalysis).delete(synchronize_session=False)
    db.query(Tender).delete(synchronize_session=False)
    db.commit()
    
    # Also clear the documents directory
    tenders_dir = Path(settings.documents_dir)
    if tenders_dir.exists():
        try:
            shutil.rmtree(tenders_dir)
            tenders_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            logger.error("failed_to_clear_pdfs", error=str(e))
            
    return {"status": "ok", "deleted": True}


# ---------------------------------------------------------------------------
# AI Analysis
# ---------------------------------------------------------------------------
@router.post("/{tender_id}/analyze", response_model=TenderResponse)
def analyze_tender(
    tender_id: int,
    model: str | None = Query(default=None),
    manufacturer_id: int | None = Query(default=None, description="Filter products by manufacturer (optional)"),
    db: Session = Depends(get_db),
):
    tender = _query_tenders(db).filter(Tender.id == tender_id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")

    if not model:
        from ...common.models import AppSetting
        row = db.query(AppSetting).filter(AppSetting.key == "ollama_active_model").first()
        model = row.value if row else settings.ollama_active_model

    # Get products from manufacturers (since we're a distributor)
    product_query = db.query(Product).join(Manufacturer).filter(Manufacturer.is_active == True)
    if manufacturer_id:
        product_query = product_query.filter(Product.manufacturer_id == manufacturer_id)

    products = product_query.limit(150).all()
    product_payload = [
        {
            "name": p.name,
            "description": p.description or "",
            "category": p.category or "",
            "manufacturer": p.manufacturer.name if p.manufacturer else "",
            "brand": p.brand or "",
            "sku": p.sku_code or "",
        }
        for p in products
    ]

    service = TenderAnalysisService()
    tender_payload = {
        "title": tender.title,
        "description": tender.description or "",
        "department": tender.department,
        "state": tender.state,
        "category": tender.category,
        "emd_amount": tender.emd_amount,
        "closing_date": tender.closing_date.isoformat() if tender.closing_date else None,
        "local_document_path": tender.local_document_path,
    }
    result = service.analyze(tender_payload, product_payload, model=model)

    analysis = db.query(TenderAnalysis).filter(TenderAnalysis.tender_id == tender_id).first()
    if not analysis:
        analysis = TenderAnalysis(tender_id=tender_id)
        db.add(analysis)

    analysis.summary = result.get("summary")
    analysis.matching_products = json.dumps(result.get("matching_products", []))
    analysis.missing_products = json.dumps(result.get("missing_products", []))
    analysis.eligibility = result.get("eligibility")
    analysis.required_certificates = json.dumps(result.get("required_certificates", []))
    analysis.emd_amount = result.get("emd_amount")
    analysis.suitability_score = result.get("suitability_score")
    analysis.risk_level = result.get("risk_level")
    analysis.risk_analysis = result.get("risk_analysis")
    analysis.recommendation = result.get("recommendation")
    analysis.ai_success = result.get("ai_success", False)
    analysis.model_used = result.get("model_used")
    analysis.raw_response = result.get("raw_response", "")

    db.commit()
    return _to_tender_response(_query_tenders(db).filter(Tender.id == tender_id).first())


@router.post("/analyze-all")
def analyze_all_tenders(
    background_tasks: BackgroundTasks,
    model: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    tenders = db.query(Tender.id).filter(Tender.status == "open").all()
    tender_ids = [t[0] for t in tenders]

    if not model:
        from ...common.models import AppSetting
        row = db.query(AppSetting).filter(AppSetting.key == "ollama_active_model").first()
        model = row.value if row else settings.ollama_active_model

    # Pre-fetch manufacturer products for background task
    products = db.query(Product).join(Manufacturer).filter(Manufacturer.is_active == True).limit(150).all()
    product_payload = [
        {
            "name": p.name,
            "description": p.description or "",
            "category": p.category or "",
            "manufacturer": p.manufacturer.name if p.manufacturer else "",
            "brand": p.brand or "",
            "sku": p.sku_code or "",
        }
        for p in products
    ]

    def _run(ids: list[int], prod_payload: list[dict]):
        _db = SessionLocal()
        try:
            service = TenderAnalysisService()
            tenders_to_analyze = _db.query(Tender).filter(Tender.id.in_(ids)).all()
            for t in tenders_to_analyze:
                try:
                    result = service.analyze(
                        {"title": t.title, "description": t.description or ""},
                        prod_payload,
                        model=model,
                    )
                    existing = _db.query(TenderAnalysis).filter(TenderAnalysis.tender_id == t.id).first()
                    if not existing:
                        existing = TenderAnalysis(tender_id=t.id)
                        _db.add(existing)
                    existing.summary = result.get("summary")
                    existing.matching_products = json.dumps(result.get("matching_products", []))
                    existing.suitability_score = result.get("suitability_score")
                    existing.risk_level = result.get("risk_level")
                    existing.recommendation = result.get("recommendation")
                    existing.ai_success = result.get("ai_success", False)
                    existing.model_used = result.get("model_used")
                    _db.commit()
                except Exception as exc:
                    logger.error("analyze_all_error", tender_id=t.id, error=str(exc))
        finally:
            _db.close()

    background_tasks.add_task(_run, tender_ids, product_payload)
    return {"status": "started", "tender_count": len(tender_ids)}


@router.put("/{tender_id}/analysis/manual", response_model=TenderResponse)
def update_manual_analysis(tender_id: int, payload: ManualAnalysisRequest, db: Session = Depends(get_db)):
    tender = _query_tenders(db).filter(Tender.id == tender_id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
        
    analysis = db.query(TenderAnalysis).filter(TenderAnalysis.tender_id == tender_id).first()
    if not analysis:
        analysis = TenderAnalysis(tender_id=tender_id)
        db.add(analysis)
        
    analysis.manual_notes = payload.manual_notes
    analysis.user_score = payload.user_score
    db.commit()
    return _to_tender_response(_query_tenders(db).filter(Tender.id == tender_id).first())


@router.get("/{tender_id}/document")
def get_tender_document(tender_id: int, db: Session = Depends(get_db)):
    tender = db.query(Tender).filter(Tender.id == tender_id).first()
    if not tender or not tender.local_document_path:
        raise HTTPException(status_code=404, detail="Document not found")
        
    if not os.path.exists(tender.local_document_path):
        raise HTTPException(status_code=404, detail="Document file is missing from disk")
        
    return FileResponse(
        tender.local_document_path, 
        media_type="application/pdf", 
        filename=os.path.basename(tender.local_document_path)
    )



# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
@router.get("/export/csv")
def export_tenders_csv(db: Session = Depends(get_db)):
    tenders = _query_tenders(db).order_by(Tender.created_at.desc()).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "ID", "Title", "Source", "Department", "State", "Category",
        "Status", "EMD Amount", "Estimated Value",
        "Publication Date", "Closing Date", "Tender URL",
        "Suitability Score", "Risk Level", "Recommendation",
    ])
    for t in tenders:
        a = t.analysis
        writer.writerow([
            t.id, t.title, t.source.name if t.source else "",
            t.department or "", t.state or "", t.category or "",
            t.status or "", t.emd_amount or "", t.estimated_value or "",
            t.publication_date.date() if t.publication_date else "",
            t.closing_date.date() if t.closing_date else "",
            t.tender_url,
            a.suitability_score if a else "",
            a.risk_level if a else "",
            a.recommendation if a else "",
        ])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=tenders_export.csv"},
    )
