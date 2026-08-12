"""
Ollama Analysis Service — minimal token footprint.
Analyzes tender PDF text against manufacturer inventory using a local Ollama instance.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import httpx
from sqlalchemy.orm import Session

from ...common.models import Manufacturer, Product, Tender, TenderAnalysis
from ...core.logging_config import get_logger
from ...core.config import settings

logger = get_logger(__name__)

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", settings.ollama_base_url)
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", settings.ollama_active_model)

# Strictly bounded prompt template — keeps token count low and output deterministic.
_PROMPT_TEMPLATE = (
    "You are a procurement analyst. Analyze the following technical specification text "
    "against the product inventory listed below.\n\n"
    "SPECIFICATION TEXT (excerpt):\n{spec_text}\n\n"
    "INVENTORY PRODUCTS:\n{inventory}\n\n"
    "Respond ONLY with valid JSON (no markdown, no extra text) matching this exact schema:\n"
    '{{"compatibility_percentage": <0-100 integer>, '
    '"matched_items": [<product names that match>], '
    '"gap_analysis": "<one paragraph of gaps or missing items>"}}'
)


def _build_prompt(spec_text: str, products: list[str]) -> str:
    # Cap spec text at 1200 chars and inventory at 300 chars to stay within free limits
    truncated_spec = spec_text[:1200].replace("\n", " ")
    inventory_str = "\n".join(f"- {p}" for p in products[:20])[:300]
    return _PROMPT_TEMPLATE.format(spec_text=truncated_spec, inventory=inventory_str)


def _call_ollama(prompt: str) -> dict | None:
    """POST to Ollama generate endpoint. Returns parsed JSON or None."""
    try:
        payload = {
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.1, "num_predict": 512},
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(f"{OLLAMA_BASE_URL}/api/generate", json=payload)
            resp.raise_for_status()
            raw_text = resp.json().get("response", "")

        # Attempt to parse JSON from the response
        # Strip any accidental markdown fences
        clean = raw_text.strip()
        if clean.startswith("```"):
            clean = clean.split("```")[1]
            if clean.startswith("json"):
                clean = clean[4:]
        return json.loads(clean.strip())
    except json.JSONDecodeError as exc:
        logger.warning("ollama_json_parse_failed", error=str(exc), raw=raw_text[:200])
        return None
    except Exception as exc:
        logger.error("ollama_call_failed", error=str(exc))
        return None


def analyze_tenders_with_ollama(
    db: Session,
    manufacturer_ids: list[int] | None = None,
) -> list[dict]:
    """
    Fetch top 5 recently stored tenders that have extracted PDF text,
    optionally filtered by manufacturer, and run Ollama analysis on each.
    Returns list of result dicts.
    """
    # Build product list from selected manufacturers (or all if none specified)
    product_query = db.query(Product)
    if manufacturer_ids:
        product_query = product_query.filter(Product.manufacturer_id.in_(manufacturer_ids))
    products = [p.name for p in product_query.all()]

    if not products:
        logger.warning("ollama_no_products_found")
        return []

    # Fetch top 5 tenders with PDF text, newest first
    tenders = (
        db.query(Tender)
        .filter(Tender.tender_document_text.isnot(None))
        .filter(Tender.tender_document_text != "")
        .order_by(Tender.created_at.desc())
        .limit(5)
        .all()
    )

    results = []
    for tender in tenders:
        prompt = _build_prompt(tender.tender_document_text, products)
        analysis_data = _call_ollama(prompt)

        if analysis_data:
            compat_pct = int(analysis_data.get("compatibility_percentage", 0))
            matched = analysis_data.get("matched_items", [])
            gap = analysis_data.get("gap_analysis", "")

            # Upsert into TenderAnalysis table
            ta = db.query(TenderAnalysis).filter(TenderAnalysis.tender_id == tender.id).first()
            if not ta:
                ta = TenderAnalysis(tender_id=tender.id)
                db.add(ta)

            ta.model_used = OLLAMA_MODEL
            ta.suitability_score = float(compat_pct)
            ta.matching_products = json.dumps(matched)
            ta.risk_analysis = gap
            ta.ai_success = True
            ta.raw_response = json.dumps(analysis_data)
            ta.updated_at = datetime.now(timezone.utc)

            # Also cache the full JSON blob on the tender row for quick retrieval
            tender.tender_analysis_json = json.dumps(analysis_data)
            db.commit()

            results.append({
                "tender_id": tender.id,
                "title": tender.title,
                "compatibility_percentage": compat_pct,
                "matched_items": matched,
                "gap_analysis": gap,
            })
        else:
            results.append({
                "tender_id": tender.id,
                "title": tender.title,
                "error": "Ollama returned no valid JSON",
            })

    return results
