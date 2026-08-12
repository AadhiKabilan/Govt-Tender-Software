"""
Base scraper abstract class. All portal scrapers must implement this interface.
To add a new portal: subclass BaseScraper, set `portal_key` and `portal_name`,
and implement `scrape_page()`. The registry auto-discovers all subclasses.
"""
from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, AsyncGenerator


@dataclass
class ScrapedTender:
    external_id: str
    title: str
    tender_url: str
    source_portal: str  # portal_key
    description: str = ""
    department: str = ""
    state: str = ""
    category: str = ""
    emd_amount: float | None = None
    estimated_value: float | None = None
    publication_date: datetime | None = None
    closing_date: datetime | None = None
    document_url: str = ""
    status: str = "open"
    bid_number: str = ""
    quantity: int | None = None
    ministry: str = ""
    end_date: datetime | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "external_id": self.external_id,
            "bid_number": self.bid_number or self.external_id,
            "title": self.title,
            "tender_url": self.tender_url,
            "source_portal": self.source_portal,
            "description": self.description,
            "department": self.department,
            "ministry": self.ministry,
            "state": self.state,
            "category": self.category,
            "quantity": self.quantity or 0,
            "emd_amount": self.emd_amount,
            "estimated_value": self.estimated_value,
            "publication_date": self.publication_date.isoformat() if self.publication_date else None,
            "closing_date": (self.closing_date or self.end_date).isoformat() if (self.closing_date or self.end_date) else None,
            "end_date": (self.end_date or self.closing_date).isoformat() if (self.end_date or self.closing_date) else None,
            "document_url": self.document_url,
            "status": self.status,
            "extra": self.extra,
        }


class BaseScraper(ABC):
    portal_key: str = "base"
    portal_name: str = "Base"
    portal_url: str = ""

    def __init__(self, timeout: int = 30, retry_count: int = 3, rate_limit_delay: float = 1.5) -> None:
        self.timeout = timeout
        self.retry_count = retry_count
        self.rate_limit_delay = rate_limit_delay

    @abstractmethod
    async def scrape_page(self, page_num: int, keyword: str = "") -> list[ScrapedTender]:
        """Scrape a single listing page. Returns list of tenders found."""
        ...

    @abstractmethod
    async def get_total_pages(self, keyword: str = "") -> int:
        """Return total number of pages for the listing."""
        ...

    async def scrape_all(self, keyword: str = "", max_pages: int = 5, cancel_event: Any | None = None) -> AsyncGenerator[list[ScrapedTender], None]:
        """Scrape multiple pages with retry and rate limiting. Yields page by page."""
        from ...core.logging_config import get_logger
        logger = get_logger(self.__class__.__name__)

        try:
            total_pages = await self.get_total_pages(keyword)
            pages_to_scrape = min(total_pages, max_pages)
        except Exception as exc:
            logger.warning("get_total_pages_failed", portal=self.portal_key, error=str(exc))
            pages_to_scrape = max_pages

        for page_num in range(1, pages_to_scrape + 1):
            if cancel_event and cancel_event.is_set():
                logger.info("scrape_cancelled", portal=self.portal_key, pages_scraped=page_num - 1)
                break
                
            for attempt in range(self.retry_count):
                try:
                    tenders = await self.scrape_page(page_num, keyword)
                    yield tenders
                    logger.info(
                        "page_scraped",
                        portal=self.portal_key,
                        page=page_num,
                        count=len(tenders),
                    )
                    await asyncio.sleep(self.rate_limit_delay)
                    break
                except Exception as exc:
                    logger.warning(
                        "page_scrape_failed",
                        portal=self.portal_key,
                        page=page_num,
                        attempt=attempt + 1,
                        error=str(exc),
                    )
                    if attempt < self.retry_count - 1:
                        await asyncio.sleep(self.rate_limit_delay * (attempt + 1))
