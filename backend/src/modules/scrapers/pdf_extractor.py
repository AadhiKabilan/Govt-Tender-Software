import asyncio
import io
import os
from pathlib import Path
from urllib.parse import urljoin
import httpx
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

from ...core.database import SessionLocal
from ...common.models import Tender
from ...core.logging_config import get_logger
from ...core.config import settings

logger = get_logger(__name__)


def _extract_text_from_pdf_bytes(data: bytes, max_chars: int = 8000) -> str:
    """Extract plain text from raw PDF bytes using pypdf. Returns empty string on failure."""
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        parts = []
        for page in reader.pages:
            text = page.extract_text() or ""
            parts.append(text)
            if sum(len(p) for p in parts) >= max_chars:
                break
        return " ".join(parts)[:max_chars].strip()
    except Exception as exc:
        logger.warning("pdf_text_extract_failed", error=str(exc))
        return ""


async def fetch_tender_document(tender_id: int):
    """
    Background task to extract full details and download PDF for a given tender.
    After download, extracts raw text via pypdf and saves to tender_document_text.
    """
    db = SessionLocal()
    try:
        tender = db.query(Tender).filter(Tender.id == tender_id).first()
        if not tender or not tender.tender_url:
            return

        logger.info("fetching_tender_details", tender_id=tender_id, url=tender.tender_url)

        is_direct_pdf = (
            "bidplus.gem.gov.in/showbidDocument" in tender.tender_url
            or tender.tender_url.lower().endswith(".pdf")
        )
        if is_direct_pdf:
            pdf_url = tender.tender_url
            tender.document_url = pdf_url
            tenders_dir = Path(settings.documents_dir)
            tenders_dir.mkdir(parents=True, exist_ok=True)
            local_path = tenders_dir / f"tender_{tender.id}.pdf"

            try:
                async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
                    resp = await client.get(
                        pdf_url,
                        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
                    )
                    if resp.status_code == 200 and len(resp.content) > 100:
                        pdf_bytes = resp.content
                        with open(local_path, "wb") as f:
                            f.write(pdf_bytes)
                        tender.local_document_path = str(local_path)
                        logger.info("pdf_downloaded_direct", tender_id=tender.id, path=str(local_path))

                        extracted = _extract_text_from_pdf_bytes(pdf_bytes)
                        if extracted:
                            tender.tender_document_text = extracted
                            logger.info("pdf_text_extracted", tender_id=tender.id, chars=len(extracted))
                        db.commit()
            except Exception as e:
                logger.warning("pdf_direct_download_failed", tender_id=tender.id, error=str(e))
            return

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(viewport={'width': 1280, 'height': 800})
            page = await context.new_page()

            try:
                await page.goto(tender.tender_url, timeout=30000, wait_until="domcontentloaded")

                pdf_url = None
                description = tender.description or ""

                content_html = await page.content()
                soup = BeautifulSoup(content_html, "html.parser")

                # Search for PDF links — prioritise explicit .pdf hrefs
                for a in soup.find_all('a', href=True):
                    href = a['href']
                    text = a.get_text().lower()
                    if '.pdf' in href.lower() or 'download' in text or 'document' in text:
                        if not href.startswith('javascript:'):
                            candidate = urljoin(tender.tender_url, href)
                            if '.pdf' in candidate.lower():
                                pdf_url = candidate
                                break

                # Enhance description if very short
                if len(description) < 50:
                    content_div = soup.find('div', class_='content') or soup.find('table')
                    if content_div:
                        text = content_div.get_text(separator=' ', strip=True)
                        if len(text) > 50:
                            description = text[:1500]
                            tender.description = description

                if pdf_url:
                    tender.document_url = pdf_url
                    tenders_dir = Path(settings.documents_dir)
                    tenders_dir.mkdir(parents=True, exist_ok=True)
                    local_path = tenders_dir / f"tender_{tender.id}.pdf"

                    async with httpx.AsyncClient(timeout=30.0) as client:
                        resp = await client.get(pdf_url)
                        if resp.status_code == 200:
                            pdf_bytes = resp.content
                            with open(local_path, "wb") as f:
                                f.write(pdf_bytes)
                            tender.local_document_path = str(local_path)
                            logger.info("pdf_downloaded", tender_id=tender.id, path=str(local_path))

                            # ── Extract text from downloaded PDF ──
                            extracted = _extract_text_from_pdf_bytes(pdf_bytes)
                            if extracted:
                                tender.tender_document_text = extracted
                                logger.info("pdf_text_extracted", tender_id=tender.id, chars=len(extracted))
                        else:
                            logger.warning("pdf_download_failed", tender_id=tender.id, status=resp.status_code)

                db.commit()

            except Exception as e:
                logger.error("playwright_fetch_failed", tender_id=tender_id, error=str(e))
            finally:
                await browser.close()

    finally:
        db.close()


import threading
from concurrent.futures import ThreadPoolExecutor

_pdf_executor = ThreadPoolExecutor(max_workers=3)

def trigger_fetch_document(tender_id: int):
    def run():
        asyncio.run(fetch_tender_document(tender_id))
    _pdf_executor.submit(run)
