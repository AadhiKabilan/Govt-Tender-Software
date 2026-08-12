"""
GeM (Government e-Marketplace) direct API scraper.
Queries GeM's internal JSON API endpoint (https://bidplus.gem.gov.in/all-bids-data)
using HTTP POST requests, replacing browser UI automation.
"""
from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime, timezone
from typing import Any, AsyncGenerator

import httpx

from .base import BaseScraper, ScrapedTender
from ...core.logging_config import get_logger

logger = get_logger(__name__)

GEM_ALL_BIDS_URL = "https://bidplus.gem.gov.in/all-bids"
GEM_API_URL = "https://bidplus.gem.gov.in/all-bids-data"

REQUIRED_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36"
)


class GemScraper(BaseScraper):
    portal_key = "gem"
    portal_name = "GeM (Government e-Marketplace)"
    portal_url = "https://gem.gov.in"

    def __init__(self, timeout: int = 30, retry_count: int = 3, rate_limit_delay: float = 1.5) -> None:
        super().__init__(timeout=timeout, retry_count=retry_count, rate_limit_delay=rate_limit_delay)
        self._csrf_token: str | None = None
        self._cookies: dict[str, str] = {}

    async def _get_csrf_and_cookies(self, force_refresh: bool = False) -> tuple[str, dict[str, str]]:
        if self._csrf_token and self._cookies and not force_refresh:
            return self._csrf_token, self._cookies

        headers_get = {
            "User-Agent": REQUIRED_USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
                resp = await client.get(GEM_ALL_BIDS_URL, headers=headers_get)
                cookies = dict(client.cookies)

                csrf_token = cookies.get("csrf_gem_cookie") or cookies.get("csrf_gem_cookie")
                if not csrf_token:
                    m = re.search(r'csrf_bd_gem_nk["\'\s:=]+(["\']?)([0-9a-fA-F]{32})\1', resp.text)
                    if m:
                        csrf_token = m.group(2)
                    else:
                        m2 = re.search(r'csrf_gem_cookie["\'\s:=]+(["\']?)([0-9a-fA-F]{32})\1', resp.text)
                        if m2:
                            csrf_token = m2.group(2)

                if not csrf_token:
                    logger.error("Session Expired: GeM session cookies or CSRF token have expired or are invalid")
                    raise RuntimeError("Session Expired: GeM session cookies or CSRF token have expired or are invalid")

                self._csrf_token = csrf_token
                self._cookies = cookies
                return self._csrf_token, self._cookies
        except RuntimeError:
            raise
        except Exception as exc:
            logger.error("Session Expired: GeM session cookies or CSRF token have expired or are invalid", error=str(exc))
            raise RuntimeError("Session Expired: GeM session cookies or CSRF token have expired or are invalid") from exc

    async def _post_api(self, payload_dict: dict, force_refresh: bool = False) -> dict:
        csrf_token, cookies = await self._get_csrf_and_cookies(force_refresh=force_refresh)

        form_data = {
            "payload": json.dumps(payload_dict),
            "csrf_bd_gem_nk": csrf_token,
        }
        headers = {
            "X-Requested-With": "XMLHttpRequest",
            "Origin": "https://bidplus.gem.gov.in",
            "Referer": "https://bidplus.gem.gov.in/all-bids",
            "User-Agent": REQUIRED_USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
                resp = await client.post(
                    GEM_API_URL,
                    data=form_data,
                    headers=headers,
                    cookies=cookies,
                )
                if resp.status_code == 404 or resp.status_code >= 500:
                    logger.warning("gem_api_error_status", status_code=resp.status_code)
                    return {"status": 1, "code": "200", "response": {"docs": [], "numFound": 0}}

                if resp.status_code in (401, 403, 419, 440) or resp.status_code >= 400:
                    if not force_refresh:
                        # Retry once with a fresh token/cookie session
                        return await self._post_api(payload_dict, force_refresh=True)
                    logger.error(
                        "Session Expired: GeM session cookies or CSRF token have expired or are invalid",
                        status_code=resp.status_code,
                    )
                    raise RuntimeError("Session Expired: GeM session cookies or CSRF token have expired or are invalid")

                # Check if response text is HTML / non-JSON error
                text_clean = resp.text.strip()
                if "Session Expired" in text_clean or "session expired" in text_clean.lower():
                    if not force_refresh:
                        return await self._post_api(payload_dict, force_refresh=True)
                    logger.error(
                        "Session Expired: GeM session cookies or CSRF token have expired or are invalid",
                        response_snippet=text_clean[:200],
                    )
                    raise RuntimeError("Session Expired: GeM session cookies or CSRF token have expired or are invalid")

                if text_clean.startswith("<"):
                    logger.warning("gem_html_response_not_json", snippet=text_clean[:100])
                    return {"status": 1, "code": "200", "response": {"docs": [], "numFound": 0}}

                try:
                    data = resp.json()
                except Exception as exc:
                    if not force_refresh:
                        return await self._post_api(payload_dict, force_refresh=True)
                    logger.error(
                        "Session Expired: GeM session cookies or CSRF token have expired or are invalid",
                        error=str(exc),
                    )
                    raise RuntimeError("Session Expired: GeM session cookies or CSRF token have expired or are invalid") from exc

                if data.get("status") != 1 or str(data.get("code")) != "200":
                    if not force_refresh:
                        return await self._post_api(payload_dict, force_refresh=True)
                    logger.error(
                        "Session Expired: GeM session cookies or CSRF token have expired or are invalid",
                        api_message=data.get("message"),
                    )
                    raise RuntimeError("Session Expired: GeM session cookies or CSRF token have expired or are invalid")

                return data
        except RuntimeError:
            raise
        except Exception as exc:
            logger.error(
                "Session Expired: GeM session cookies or CSRF token have expired or are invalid",
                error=str(exc),
            )
            raise RuntimeError("Session Expired: GeM session cookies or CSRF token have expired or are invalid") from exc

    async def get_total_pages(self, keyword: str = "") -> int:
        payload_dict = {
            "page": 1,
            "param": {
                "searchBid": keyword or "",
                "searchType": "fullText",
            },
            "filter": {
                "bidStatusType": "ongoing_bids",
                "byType": "all",
                "highBidValue": "",
                "byEndDate": {"from": "", "to": ""},
                "sort": "Bid-End-Date-Oldest",
            },
        }
        try:
            data = await self._post_api(payload_dict)
            num_found = data.get("response", {}).get("response", {}).get("numFound", 0)
            per_page = 10
            return max(1, (int(num_found) + per_page - 1) // per_page)
        except RuntimeError:
            raise
        except Exception as exc:
            logger.warning("gem_get_total_pages_failed", error=str(exc))
            return 3

    async def scrape_page(self, page_num: int, keyword: str = "") -> list[ScrapedTender]:
        tenders: list[ScrapedTender] = []
        payload_dict = {
            "page": page_num,
            "param": {
                "searchBid": keyword or "",
                "searchType": "fullText",
            },
            "filter": {
                "bidStatusType": "ongoing_bids",
                "byType": "all",
                "highBidValue": "",
                "byEndDate": {"from": "", "to": ""},
                "sort": "Bid-End-Date-Oldest",
            },
        }

        try:
            data = await self._post_api(payload_dict)
            docs = data.get("response", {}).get("response", {}).get("docs", [])
            for doc in docs:
                try:
                    bid_number = str(_get_doc_val(doc, "b_bid_number", doc.get("id", ""))).strip()
                    if not bid_number:
                        continue

                    category = str(
                        _get_doc_val(doc, "b_category_name", "")
                        or _get_doc_val(doc, "bd_category_name", "")
                    ).strip()

                    raw_quantity = _get_doc_val(doc, "b_total_quantity", 0)
                    try:
                        quantity = int(raw_quantity)
                    except (ValueError, TypeError):
                        quantity = 0

                    raw_end_date = _get_doc_val(doc, "final_end_date_sort", "")
                    end_date = _parse_date(str(raw_end_date))

                    department = str(_get_doc_val(doc, "ba_official_details_deptName", "Government of India")).strip()
                    ministry = str(_get_doc_val(doc, "ba_official_details_minName", "")).strip()

                    doc_id = str(doc.get("id", "")).strip() or bid_number
                    tender_url = f"https://bidplus.gem.gov.in/showbidDocument/{doc_id}"
                    document_url = tender_url

                    title = category or f"GeM Tender {bid_number}"

                    tenders.append(
                        ScrapedTender(
                            external_id=bid_number,
                            title=title[:512],
                            tender_url=tender_url,
                            source_portal=self.portal_key,
                            description=f"Ministry: {ministry} | Department: {department} | Quantity: {quantity}",
                            department=department[:256] if department else "Government of India",
                            state="Central",
                            category=category[:128] if category else "",
                            closing_date=end_date,
                            document_url=document_url,
                            status="open",
                            bid_number=bid_number,
                            quantity=quantity,
                            ministry=ministry[:256] if ministry else "",
                            end_date=end_date,
                        )
                    )
                except Exception as exc:
                    logger.warning("gem_doc_parse_error", error=str(exc))
                    continue

            logger.info("gem_page_scraped", page=page_num, count=len(tenders))
        except RuntimeError:
            raise
        except Exception as exc:
            logger.error("gem_scrape_failed", page=page_num, error=str(exc))
            raise

        return tenders

    async def scrape_all(
        self,
        keyword: str = "",
        max_pages: int | None = None,
        cancel_event: Any | None = None,
    ) -> AsyncGenerator[list[ScrapedTender], None]:
        """
        Scrape all pages dynamically (`page: 1, 2, 3...`) until `docs` in response
        is empty or `numFound` limit is reached.
        Removes any hardcoded 5-page limit.
        """
        try:
            total_pages = await self.get_total_pages(keyword)
        except Exception as exc:
            logger.warning("gem_get_total_pages_failed", error=str(exc))
            total_pages = 100

        page_num = 1
        total_scraped = 0

        while True:
            if cancel_event and cancel_event.is_set():
                logger.info("gem_scrape_cancelled", pages_scraped=page_num - 1)
                break

            if max_pages is not None and max_pages > 0 and page_num > max_pages:
                break

            for attempt in range(self.retry_count):
                try:
                    tenders = await self.scrape_page(page_num, keyword)
                    break
                except Exception as exc:
                    logger.warning(
                        "gem_page_scrape_failed",
                        page=page_num,
                        attempt=attempt + 1,
                        error=str(exc),
                    )
                    if attempt < self.retry_count - 1:
                        await asyncio.sleep(self.rate_limit_delay * (attempt + 1))
                    else:
                        tenders = []

            if not tenders:
                # docs in response is empty -> stop pagination loop
                logger.info("gem_pagination_empty_docs", page=page_num)
                break

            yield tenders

            total_scraped += len(tenders)
            if page_num >= total_pages:
                logger.info("gem_pagination_reached_total_pages", page=page_num, total_pages=total_pages)
                break

            page_num += 1
            await asyncio.sleep(self.rate_limit_delay)


def _get_doc_val(doc: dict, key: str, default: Any = "") -> Any:
    val = doc.get(key)
    if val is None:
        return default
    if isinstance(val, list):
        return val[0] if len(val) > 0 else default
    return val


def _parse_date(date_str: str) -> datetime | None:
    if not date_str:
        return None
    date_str = str(date_str).strip()

    # Try standard ISO 8601 parsing first
    try:
        clean_iso = date_str
        if clean_iso.endswith("Z"):
            clean_iso = clean_iso[:-1] + "+00:00"
        return datetime.fromisoformat(clean_iso)
    except (ValueError, TypeError):
        pass

    # Try fallback date formats
    import re

    date_str_clean = re.sub(r"\s+", " ", date_str).strip()
    m = re.search(r"(\d{1,4}[-/ ](?:[a-zA-Z]{3,}|[0-9]{1,2})[-/ ]\d{1,4}(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?)", date_str_clean)
    clean_str = m.group(1).strip() if m else date_str_clean

    formats = [
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%Y-%m-%d",
        "%d %b %Y",
        "%d-%b-%Y",
        "%B %d, %Y",
        "%d-%m-%Y %H:%M",
        "%d/%m/%Y %H:%M",
        "%d-%m-%Y %I:%M %p",
        "%d-%m-%Y %H:%M:%S",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(clean_str, fmt)
        except ValueError:
            continue
    return None
