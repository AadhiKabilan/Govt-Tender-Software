"""
Scraper orchestration service — runs scrapers, deduplicates, saves to DB.
"""
from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from threading import Event

from sqlalchemy.orm import Session

from ...common.models import ScrapeHistory, Tender, TenderSource, Inventory, Product
from ...core.logging_config import get_logger
from .base import ScrapedTender
from .registry import get_registry
from .pdf_extractor import trigger_fetch_document

logger = get_logger(__name__)

# Global registry to track cancellation events for active scrapers
_CANCEL_EVENTS: dict[str, Event] = {}


def cancel_scraper(portal_key: str | None = None) -> None:
    """Trigger the cancel event for a specific scraper or all active scrapers."""
    if portal_key:
        if portal_key in _CANCEL_EVENTS:
            _CANCEL_EVENTS[portal_key].set()
    else:
        for ev in _CANCEL_EVENTS.values():
            ev.set()


def get_active_scrapers() -> list[str]:
    """Return a list of portal keys currently running."""
    return list(_CANCEL_EVENTS.keys())


def _ensure_source(db: Session, portal_key: str, portal_name: str, portal_url: str) -> TenderSource:
    source = db.query(TenderSource).filter(TenderSource.portal_key == portal_key).first()
    if not source:
        source = TenderSource(
            name=portal_name,
            url=portal_url,
            portal_key=portal_key,
            is_active=True,
        )
        db.add(source)
        db.commit()
        db.refresh(source)
    return source


def _save_scraped_tenders(
    db: Session,
    source: TenderSource,
    tenders: list[ScrapedTender],
    manufacturer_id: int | None = None,
    product_id: int | None = None,
) -> tuple[int, int, list[dict]]:
    """Save scraped tenders with deduplication. Returns (new_count, updated_count, parsed_tenders)."""
    new_count = 0
    updated_count = 0
    seen_external_ids = set()
    seen_bid_numbers = set()
    parsed_tenders = []

    for t in tenders:
        if not t.title or not t.external_id:
            continue
            
        bid_num = t.bid_number or t.external_id
        # Local deduplication (prevents constraint errors if scrape returned dupes)
        if t.external_id in seen_external_ids or bid_num in seen_bid_numbers:
            continue
        seen_external_ids.add(t.external_id)
        seen_bid_numbers.add(bid_num)
        parsed_tenders.append(t.to_dict())

        # Database deduplication by bid_number OR external_id
        existing = db.query(Tender).filter(
            (Tender.bid_number == bid_num) | (Tender.external_id == t.external_id)
        ).first()
        if existing:
            # Overwrite existing record with the fresh scraped version (do not create duplicates)
            existing.external_id = t.external_id
            existing.bid_number = bid_num
            existing.title = t.title
            existing.tender_url = t.tender_url
            existing.source_id = source.id
            if manufacturer_id is not None:
                existing.manufacturer_id = manufacturer_id
            if product_id is not None:
                existing.product_id = product_id
            if t.description:
                existing.description = t.description
            if t.department:
                existing.department = t.department
            if t.ministry:
                existing.ministry = t.ministry
            if t.state:
                existing.state = t.state
            if t.category:
                existing.category = t.category
            if t.quantity is not None:
                existing.quantity = t.quantity
            if t.emd_amount is not None:
                existing.emd_amount = t.emd_amount
            if t.estimated_value is not None:
                existing.estimated_value = t.estimated_value
            if t.publication_date:
                existing.publication_date = t.publication_date
            if t.closing_date or t.end_date:
                existing.closing_date = t.closing_date or t.end_date
            if t.end_date or t.closing_date:
                existing.end_date = t.end_date or t.closing_date
            if t.document_url:
                existing.document_url = t.document_url
            if t.status:
                existing.status = t.status
            existing.updated_at = datetime.now(timezone.utc)
            updated_count += 1
            continue

        new_tender = Tender(
            source_id=source.id,
            external_id=t.external_id,
            title=t.title,
            description=t.description,
            department=t.department,
            ministry=t.ministry,
            state=t.state,
            category=t.category,
            quantity=t.quantity or 0,
            tender_url=t.tender_url,
            document_url=t.document_url,
            emd_amount=t.emd_amount,
            estimated_value=t.estimated_value,
            publication_date=t.publication_date,
            closing_date=t.closing_date or t.end_date,
            end_date=t.end_date or t.closing_date,
            bid_number=t.bid_number or t.external_id,
            status=t.status or "open",
            is_new=True,
            manufacturer_id=manufacturer_id,
            product_id=product_id,
        )
        db.add(new_tender)
        new_count += 1
        
        # We need the ID for the background task, so we flush
        db.flush()
        trigger_fetch_document(new_tender.id)

    db.commit()

    # Update source stats
    source.last_scraped_at = datetime.now(timezone.utc)
    source.total_scraped = (source.total_scraped or 0) + new_count
    db.commit()

    return new_count, updated_count, parsed_tenders



def _get_manufacturer_products_list(db: Session, products_param: list[str] | None = None) -> list[str]:
    """
    Return a list of unique product names from:
    1) explicitly passed products_param if provided,
    2) the Product database table,
    3) fallback default manufacturer products JSON/list if DB is empty.
    """
    if products_param:
        cleaned = [p.strip() for p in products_param if p and p.strip()]
        if cleaned:
            return cleaned

    db_products = db.query(Product).all()
    names = set()
    for p in db_products:
        if p.name and p.name.strip():
            names.add(p.name.strip())
    if names:
        return sorted(list(names))

    # Fallback default manufacturer products list
    default_list = [
        "Wheelchair",
        "Industrial UPS",
        "Power Cable",
        "Submersible Pump",
        "Solar Street Light",
        "Hospital Bed",
        "Desktop Computer",
        "LED Luminaire",
    ]
    return default_list


def run_batch_scrape(
    db: Session,
    portal_key: str = "gem",
    max_pages_per_product: int = 2,
    delay_seconds: float = 3.0,
    trigger: str = "batch",
    products: list[str] | None = None,
) -> dict:
    """
    Automated batch scanning based on a list of manufacturers and their manufactured products.
    Iterates through each product, runs the search query against GeM API,
    applies rate limiting delays, performs deduplication, and returns a structured summary.
    """
    registry = get_registry()
    scraper = registry.get(portal_key)
    if not scraper:
        return {"status": "error", "message": f"Unknown portal: {portal_key}"}

    product_list = _get_manufacturer_products_list(db, products)
    source = _ensure_source(db, portal_key, scraper.portal_name, scraper.portal_url)
    history = ScrapeHistory(source_id=source.id, trigger=trigger, status="running")
    db.add(history)
    db.commit()
    db.refresh(history)

    cancel_event = Event()
    _CANCEL_EVENTS[portal_key] = cancel_event

    total_products_scanned = 0
    total_tenders_found = 0
    new_tenders_found = 0
    updated_tenders = 0
    product_results = []
    all_parsed_tenders = []
    has_error = False
    error_msg = ""

    logger.info(
        "batch_scrape_started",
        portal=portal_key,
        total_products=len(product_list),
        delay_seconds=delay_seconds,
    )

    try:
        for i, product_name in enumerate(product_list):
            if cancel_event.is_set():
                logger.info("batch_scrape_cancelled", product_name=product_name)
                break

            logger.info(
                "batch_scraping_product",
                product_name=product_name,
                index=i + 1,
                total=len(product_list),
            )

            async def _consume_product_tenders():
                fc, nc, uc = 0, 0, 0
                collected = []
                async for chunk in scraper.scrape_all(
                    keyword=product_name,
                    max_pages=max_pages_per_product,
                    cancel_event=cancel_event,
                ):
                    _nc, _uc, _parsed = _save_scraped_tenders(db, source, chunk)
                    nc += _nc
                    uc += _uc
                    fc += len(chunk)
                    collected.extend(_parsed)
                return fc, nc, uc, collected

            def _run_async_in_thread():
                new_loop = asyncio.new_event_loop()
                asyncio.set_event_loop(new_loop)
                try:
                    return new_loop.run_until_complete(_consume_product_tenders())
                finally:
                    new_loop.close()

            try:
                asyncio.get_running_loop()
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                    fc, nc, uc, collected = executor.submit(_run_async_in_thread).result()
            except RuntimeError:
                fc, nc, uc, collected = _run_async_in_thread()

            total_products_scanned += 1
            total_tenders_found += fc
            new_tenders_found += nc
            updated_tenders += uc
            all_parsed_tenders.extend(collected)

            product_results.append({
                "product": product_name,
                "found": fc,
                "new": nc,
                "updated": uc,
            })

            # Update ScrapeHistory progressively
            history.tenders_found = total_tenders_found
            history.tenders_new = new_tenders_found
            history.tenders_updated = updated_tenders
            db.commit()

            # Rate Limiting & Safety: configurable delay (e.g. 2-4 seconds) between product search requests
            if i < len(product_list) - 1 and not cancel_event.is_set():
                logger.info(
                    "rate_limit_delay",
                    delay_seconds=delay_seconds,
                    next_product=product_list[i + 1],
                )
                time.sleep(delay_seconds)

        status = "cancelled" if cancel_event.is_set() else "complete"
        history.status = "cancelled" if cancel_event.is_set() else "success"
        history.completed_at = datetime.now(timezone.utc)
        db.commit()

    except Exception as exc:
        has_error = True
        error_msg = str(exc)
        status = "failed"
        history.status = "failed"
        history.error_message = error_msg
        history.completed_at = datetime.now(timezone.utc)
        db.commit()
        logger.error("batch_scrape_failed", portal=portal_key, error=error_msg)
    finally:
        _CANCEL_EVENTS.pop(portal_key, None)

    summary = {
        "status": status,
        "total_products_scanned": total_products_scanned,
        "new_tenders_found": new_tenders_found,
        "updated": updated_tenders,
        "total_found": total_tenders_found,
        "products_scanned": product_results,
        "tenders": all_parsed_tenders,
    }
    if has_error:
        summary["error"] = error_msg

    logger.info(
        "batch_scrape_summary",
        total_products_scanned=total_products_scanned,
        new_tenders_found=new_tenders_found,
        updated=updated_tenders,
        status=status,
    )
    return summary


def run_scraper(
    db: Session,
    portal_key: str | None = None,
    keyword: str = "",
    max_pages: int = 5,
    trigger: str = "manual",
) -> dict:
    """
    Run one or all scrapers synchronously.
    Returns a summary of what was scraped.
    """
    if not keyword or keyword.strip().upper() in ("BATCH", "ALL", "ALL_PRODUCTS", "MANUFACTURERS"):
        logger.info("triggering_automated_batch_scrape", portal=portal_key)
        return run_batch_scrape(
            db,
            portal_key=portal_key or "gem",
            max_pages_per_product=max_pages,
            trigger=trigger,
        )

    registry = get_registry()
    if portal_key:
        scrapers_to_run = {portal_key: registry[portal_key]} if portal_key in registry else {}
    else:
        scrapers_to_run = registry

    if not scrapers_to_run:
        return {"status": "error", "message": f"Unknown portal: {portal_key}"}

    # Support comma-separated keywords (e.g. for multi-product scanning)
    keywords = [k.strip() for k in keyword.split(",") if k.strip()]

    total_new = 0
    total_found = 0
    results = []
    all_tenders = []

    for key, scraper in scrapers_to_run.items():
        source = _ensure_source(db, key, scraper.portal_name, scraper.portal_url)
        history = ScrapeHistory(source_id=source.id, trigger=trigger, status="running")
        db.add(history)
        db.commit()
        db.refresh(history)

        cancel_event = Event()
        _CANCEL_EVENTS[key] = cancel_event

        history_found = 0
        history_new = 0
        history_updated = 0
        has_error = False
        error_msg = ""
        portal_tenders = []

        try:
            for idx, kw in enumerate(keywords):
                if cancel_event.is_set():
                    break
                    
                async def _consume_and_save():
                    fc, nc, uc = 0, 0, 0
                    collected = []
                    async for chunk in scraper.scrape_all(keyword=kw, max_pages=max_pages, cancel_event=cancel_event):
                        _nc, _uc, _parsed = _save_scraped_tenders(db, source, chunk)
                        nc += _nc
                        uc += _uc
                        fc += len(chunk)
                        collected.extend(_parsed)
                        
                        # Yield results page-by-page to DB for frontend real-time UX
                        history.tenders_found = history_found + fc
                        history.tenders_new = history_new + nc
                        history.tenders_updated = history_updated + uc
                        db.commit()
                        
                    return fc, nc, uc, collected

                def _run_async_in_thread():
                    new_loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(new_loop)
                    try:
                        return new_loop.run_until_complete(_consume_and_save())
                    finally:
                        new_loop.close()

                try:
                    asyncio.get_running_loop()
                    import concurrent.futures
                    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                        fc, nc, uc, collected = executor.submit(_run_async_in_thread).result()
                except RuntimeError:
                    fc, nc, uc, collected = _run_async_in_thread()
                
                history_found += fc
                history_new += nc
                history_updated += uc
                total_found += fc
                total_new += nc
                portal_tenders.extend(collected)
                all_tenders.extend(collected)

                if idx < len(keywords) - 1 and not cancel_event.is_set():
                    time.sleep(2.5)
                
            # Check if it was cancelled
            status = "cancelled" if cancel_event.is_set() else "success"
            if has_error:
                status = "failed"
                history.error_message = error_msg
                
            history.status = status
            history.tenders_found = history_found
            history.tenders_new = history_new
            history.tenders_updated = history_updated
            history.completed_at = datetime.now(timezone.utc)
            db.commit()

            results.append({
                "portal": key,
                "found": history_found,
                "new": history_new,
                "updated": history_updated,
                "status": status,
                "tenders": portal_tenders,
            })
            logger.info(f"scrape_{status}", portal=key, found=history_found, new=history_new)

        except Exception as exc:
            has_error = True
            error_msg = str(exc)
            history.status = "failed"
            history.error_message = error_msg
            history.completed_at = datetime.now(timezone.utc)
            db.commit()
            results.append({"portal": key, "status": "failed", "error": error_msg, "tenders": portal_tenders})
            logger.error("scrape_failed", portal=key, error=error_msg)
        finally:
            _CANCEL_EVENTS.pop(key, None)

    return {
        "status": "complete",
        "total_found": total_found,
        "total_new": total_new,
        "tenders": all_tenders,
        "portals": results,
    }
