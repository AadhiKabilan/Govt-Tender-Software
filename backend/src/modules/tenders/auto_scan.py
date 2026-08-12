"""
Auto-Scan Service — runs full product catalog scan against GeM direct POST API
with rate-limit delays, status tracking, and non-blocking background execution.
"""
from __future__ import annotations

import asyncio
import threading
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ...common.models import Manufacturer, Product, ScanHistory, Tender, TenderSource
from ...core.logging_config import get_logger
from ..scrapers.registry import get_registry
from ..scrapers.service import _ensure_source, _save_scraped_tenders

logger = get_logger(__name__)

# Thread-safe in-memory status dictionary
_AUTO_SCAN_STATUS: dict[str, Any] = {
    "is_scanning": False,
    "current_product": "",
    "total_scanned": 0,
    "total_products": 0,
    "new_tenders_found": 0,
    "updated_tenders": 0,
    "status": "idle",
    "started_at": None,
    "completed_at": None,
    "error": None,
}
_STATUS_LOCK = threading.Lock()
IS_SCANNING_CANCELLED = threading.Event()


def cleanup_expired_tenders(db: Session) -> int:
    """
    Deletes tenders from the DB if their end_date / closing_date
    (final_end_date_sort) passed more than 3 days ago.
    """
    from datetime import timedelta
    cutoff = datetime.now(timezone.utc) - timedelta(days=3)
    expired = db.query(Tender).filter(
        (Tender.end_date < cutoff) | (Tender.closing_date < cutoff)
    ).all()
    count = len(expired)
    for t in expired:
        db.delete(t)
    if count > 0:
        db.commit()
        logger.info("cleanup_expired_tenders_deleted", count=count)
    return count


class AutoScanService:
    @staticmethod
    def get_status() -> dict[str, Any]:
        """Return the current scan progress and status."""
        with _STATUS_LOCK:
            return dict(_AUTO_SCAN_STATUS)

    @staticmethod
    def stop_scan() -> dict[str, Any]:
        """Request the current scan to stop immediately."""
        IS_SCANNING_CANCELLED.set()
        with _STATUS_LOCK:
            if _AUTO_SCAN_STATUS.get("is_scanning", False):
                _AUTO_SCAN_STATUS["is_scanning"] = False
                _AUTO_SCAN_STATUS["status"] = "cancelling"
            return dict(_AUTO_SCAN_STATUS)

    @staticmethod
    def mark_starting() -> dict[str, Any]:
        """Mark scan as starting immediately so API caller receives is_scanning=True."""
        with _STATUS_LOCK:
            if _AUTO_SCAN_STATUS.get("is_scanning", False) and _AUTO_SCAN_STATUS.get("status") == "running":
                return dict(_AUTO_SCAN_STATUS)
            _AUTO_SCAN_STATUS.update({
                "is_scanning": True,
                "current_product": "Starting scan in background...",
                "status": "starting",
                "error": None,
            })
            return dict(_AUTO_SCAN_STATUS)

    @classmethod
    def run_full_catalog_scan(
        cls,
        db: Session,
        manufacturer_ids: list[int] | None = None,
        max_pages_per_product: int | None = None,
    ) -> dict[str, Any]:
        """
        Background worker function that:
        1. Fetches unique product names from Product table in DB (filtered by manufacturer_ids if provided).
        2. Loops through each product name and runs full page GeM scraping.
        Worker function to scan GeM for products in database or targeted manufacturers.
        Runs synchronously (intended to be called in a background thread).
        """
        with _STATUS_LOCK:
            if _AUTO_SCAN_STATUS["is_scanning"] and _AUTO_SCAN_STATUS.get("status") != "starting":
                logger.warning("auto_scan_already_running")
                return dict(_AUTO_SCAN_STATUS)

            _AUTO_SCAN_STATUS.update({
                "is_scanning": True,
                "current_product": "Initializing...",
                "total_scanned": 0,
                "total_products": 0,
                "new_tenders_found": 0,
                "updated_tenders": 0,
                "started_at": datetime.now(timezone.utc).isoformat(),
                "completed_at": None,
                "status": "running",
                "error": None,
            })

        IS_SCANNING_CANCELLED.clear()

        # Determine manufacturer description for ScanHistory
        scanned_by_manufacturer = "All"
        if manufacturer_ids and len(manufacturer_ids) > 0:
            mfrs = db.query(Manufacturer).filter(Manufacturer.id.in_(manufacturer_ids)).all()
            mfr_names = [m.name.strip() for m in mfrs if m.name]
            if mfr_names:
                scanned_by_manufacturer = ", ".join(mfr_names)

        scan_history_rec = ScanHistory(
            status="running",
            scanned_by_manufacturer=scanned_by_manufacturer,
            pages_scanned=0,
            total_products_scanned=0,
            tenders_found_count=0,
        )
        db.add(scan_history_rec)
        db.commit()
        db.refresh(scan_history_rec)

        # Run auto-cleanup of expired tenders before scan
        try:
            cleanup_expired_tenders(db)
        except Exception as exc:
            logger.warning("cleanup_expired_tenders_failed", error=str(exc))

        try:
            # 1. Fetch products directly from Product table in DB
            query = db.query(Product)
            if manufacturer_ids and len(manufacturer_ids) > 0:
                query = query.filter(Product.manufacturer_id.in_(manufacturer_ids))
                logger.info("auto_scan_targeted_manufacturers", manufacturer_ids=manufacturer_ids)
            else:
                logger.info("auto_scan_all_manufacturers")
            db_products = query.all()

            products_to_scan = []
            seen_names = set()
            for p in db_products:
                if p.name and p.name.strip():
                    name_key = p.name.strip()
                    if name_key.lower() not in seen_names:
                        seen_names.add(name_key.lower())
                        products_to_scan.append((name_key, p.id, p.manufacturer_id))
            products_to_scan.sort(key=lambda x: x[0].lower())

            # Fallback if DB table is empty and no manufacturer filter was applied
            if not products_to_scan and not manufacturer_ids:
                for fb_name in [
                    "Wheelchair",
                    "Industrial UPS",
                    "Power Cable",
                    "Submersible Pump",
                    "Solar Street Light",
                    "Hospital Bed",
                    "Desktop Computer",
                    "LED Luminaire",
                ]:
                    products_to_scan.append((fb_name, None, None))
            elif not products_to_scan and manufacturer_ids:
                logger.warning("auto_scan_no_products_for_manufacturers", manufacturer_ids=manufacturer_ids)
                with _STATUS_LOCK:
                    _AUTO_SCAN_STATUS["total_products"] = 0
                    _AUTO_SCAN_STATUS["status"] = "complete"
                    _AUTO_SCAN_STATUS["is_scanning"] = False
                    _AUTO_SCAN_STATUS["completed_at"] = datetime.now(timezone.utc).isoformat()
                    _AUTO_SCAN_STATUS["current_product"] = "No products found for selected manufacturers"
                scan_history_rec.status = "completed"
                scan_history_rec.end_time = datetime.now(timezone.utc)
                db.commit()
                return dict(_AUTO_SCAN_STATUS)

            with _STATUS_LOCK:
                _AUTO_SCAN_STATUS["total_products"] = len(products_to_scan)

            registry = get_registry()
            gem_scraper = registry.get("gem")
            if not gem_scraper:
                raise RuntimeError("GeM scraper not registered in system registry")

            source = _ensure_source(db, "gem", gem_scraper.portal_name, gem_scraper.portal_url)

            logger.info("auto_scan_started", total_products=len(products_to_scan))

            # 2. Loop through each product name
            for i, (product_name, prod_id, mfr_id) in enumerate(products_to_scan):
                with _STATUS_LOCK:
                    # Check if someone requested stop_scan externally
                    if not _AUTO_SCAN_STATUS.get("is_scanning", False) or IS_SCANNING_CANCELLED.is_set():
                        logger.info("auto_scan_stopped_externally", product=product_name)
                        break
                    _AUTO_SCAN_STATUS["current_product"] = product_name
                    _AUTO_SCAN_STATUS["total_scanned"] = i

                logger.info(
                    "auto_scanning_product",
                    product=product_name,
                    index=i + 1,
                    total=len(products_to_scan),
                )

                # 3. Call GeM direct POST API scraper using product name as searchBid
                async def _scrape_single_product():
                    fc, nc, uc = 0, 0, 0
                    max_pages_val = max_pages_per_product if (max_pages_per_product is not None and max_pages_per_product > 0) else None
                    async for chunk in gem_scraper.scrape_all(
                        keyword=product_name,
                        max_pages=max_pages_val,
                        cancel_event=IS_SCANNING_CANCELLED,
                    ):
                        if IS_SCANNING_CANCELLED.is_set():
                            break
                        _nc, _uc, _parsed = _save_scraped_tenders(
                            db, source, chunk, manufacturer_id=mfr_id, product_id=prod_id
                        )
                        nc += _nc
                        uc += _uc
                        fc += len(chunk)
                    return fc, nc, uc

                def _run_async_in_thread():
                    new_loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(new_loop)
                    try:
                        return new_loop.run_until_complete(_scrape_single_product())
                    finally:
                        new_loop.close()

                try:
                    asyncio.get_running_loop()
                    import concurrent.futures
                    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                        fc, nc, uc = executor.submit(_run_async_in_thread).result()
                except RuntimeError:
                    fc, nc, uc = _run_async_in_thread()

                with _STATUS_LOCK:
                    _AUTO_SCAN_STATUS["total_scanned"] = i + 1
                    _AUTO_SCAN_STATUS["new_tenders_found"] += nc
                    _AUTO_SCAN_STATUS["updated_tenders"] += uc

                scan_history_rec.pages_scanned += max(1, fc // 10)
                scan_history_rec.total_products_scanned = i + 1
                scan_history_rec.tenders_found_count += nc
                db.commit()

                if IS_SCANNING_CANCELLED.is_set() or not _AUTO_SCAN_STATUS.get("is_scanning", False):
                    logger.info("auto_scan_cancelled_after_product", product=product_name)
                    break

                # 4. Add time.sleep(3) between products to avoid GeM rate-limiting
                if i < len(products_to_scan) - 1 and _AUTO_SCAN_STATUS.get("is_scanning", False) and not IS_SCANNING_CANCELLED.is_set():
                    time.sleep(3.0)

            with _STATUS_LOCK:
                if IS_SCANNING_CANCELLED.is_set() or _AUTO_SCAN_STATUS.get("status") == "cancelling":
                    _AUTO_SCAN_STATUS["status"] = "cancelled"
                    scan_history_rec.status = "cancelled"
                else:
                    _AUTO_SCAN_STATUS["status"] = "complete"
                    scan_history_rec.status = "completed"
                _AUTO_SCAN_STATUS["is_scanning"] = False
                _AUTO_SCAN_STATUS["completed_at"] = datetime.now(timezone.utc).isoformat()
                _AUTO_SCAN_STATUS["current_product"] = "Scan completed"

            scan_history_rec.end_time = datetime.now(timezone.utc)
            db.commit()
            logger.info(
                "auto_scan_completed",
                total_scanned=_AUTO_SCAN_STATUS["total_scanned"],
                new_tenders=_AUTO_SCAN_STATUS["new_tenders_found"],
                updated_tenders=_AUTO_SCAN_STATUS["updated_tenders"],
            )

        except Exception as exc:
            logger.error("auto_scan_failed", error=str(exc))
            with _STATUS_LOCK:
                _AUTO_SCAN_STATUS["is_scanning"] = False
                _AUTO_SCAN_STATUS["status"] = "error"
                _AUTO_SCAN_STATUS["error"] = str(exc)
                _AUTO_SCAN_STATUS["completed_at"] = datetime.now(timezone.utc).isoformat()
                _AUTO_SCAN_STATUS["current_product"] = f"Failed: {str(exc)}"
            scan_history_rec.status = "failed"
            scan_history_rec.error_message = str(exc)
            scan_history_rec.end_time = datetime.now(timezone.utc)
            db.commit()

        with _STATUS_LOCK:
            return dict(_AUTO_SCAN_STATUS)
