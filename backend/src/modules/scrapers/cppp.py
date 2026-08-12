"""
CPP Portal (Central Public Procurement Portal) Playwright scraper.
URL: https://eprocure.gov.in/eprocure/app
"""
from __future__ import annotations

import hashlib
from datetime import datetime

from .base import BaseScraper, ScrapedTender
from .gem import _parse_date
from ...core.logging_config import get_logger

logger = get_logger(__name__)

CPPP_URL = "https://eprocure.gov.in/eprocure/app"
CPPP_SEARCH_URL = "https://eprocure.gov.in/eprocure/app?page=FrontEndLatestActiveTenders&service=page"


class CpppScraper(BaseScraper):
    portal_key = "cppp"
    portal_name = "CPP Portal (Central Public Procurement)"
    portal_url = CPPP_URL

    async def get_total_pages(self, keyword: str = "") -> int:
        return 3  # CPP Portal has complex pagination; default to 3

    async def scrape_page(self, page_num: int, keyword: str = "") -> list[ScrapedTender]:
        tenders: list[ScrapedTender] = []
        try:
            from playwright.async_api import async_playwright
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                page = await browser.new_page()
                await page.set_extra_http_headers({
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                })
                await page.goto(CPPP_SEARCH_URL, timeout=self.timeout * 1000, wait_until="domcontentloaded")
                await page.wait_for_timeout(4000)
                
                if page_num > 1:
                    try:
                        await page.click(f"a[href*='pageSubmit({page_num})']", timeout=5000)
                        await page.wait_for_timeout(3000)
                    except Exception:
                        pass

                # CPP Portal uses a table-based layout
                rows = await page.query_selector_all("table.list_table tbody tr, table tbody tr")
                for row in rows:
                    try:
                        cells = await row.query_selector_all("td")
                        if len(cells) < 3:
                            continue
                        title_cell = cells[1] if len(cells) > 1 else cells[0]
                        title = await title_cell.inner_text()
                        title = title.strip()
                        if not title or len(title) < 5:
                            continue

                        link_el = await title_cell.query_selector("a")
                        href = await link_el.get_attribute("href") if link_el else ""
                        full_url = (
                            href if href and href.startswith("http")
                            else f"https://eprocure.gov.in{href}" if href
                            else CPPP_URL
                        )
                        ext_id = f"cppp-{hashlib.md5(full_url.encode()).hexdigest()[:12]}"

                        closing_str = await cells[-1].inner_text() if cells else ""
                        closing_date = _parse_date(closing_str.strip())

                        dept = ""
                        if len(cells) > 2:
                            dept = await cells[2].inner_text()

                        tenders.append(ScrapedTender(
                            external_id=ext_id,
                            title=title[:512],
                            tender_url=full_url,
                            source_portal=self.portal_key,
                            department=dept.strip()[:256],
                            state="Central",
                            closing_date=closing_date,
                            status="open",
                        ))
                    except Exception as exc:
                        logger.debug("cppp_row_parse_error", error=str(exc))
                        continue

                await browser.close()
                logger.info("cppp_page_scraped", page=page_num, count=len(tenders))
        except Exception as exc:
            logger.error("cppp_scrape_failed", page=page_num, error=str(exc))
        return tenders
