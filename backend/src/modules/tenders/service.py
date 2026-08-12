"""
Tender analysis service — Ollama provider + structured AI output.
Now uses Manufacturer Products for matching (since we're a distributor).
"""
from __future__ import annotations

import json
import os
from typing import Any
from pathlib import Path
import pypdf

import httpx

from ...core.config import settings
from ...core.logging_config import get_logger

logger = get_logger(__name__)


class OllamaProvider:
    """Provider for Ollama local LLM inference."""

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")

    def is_available(self) -> bool:
        try:
            with httpx.Client(timeout=5) as client:
                response = client.get(f"{self.base_url}/api/tags")
                return response.status_code == 200
        except Exception:
            return False

    def list_models(self) -> list[str]:
        try:
            with httpx.Client(timeout=10) as client:
                response = client.get(f"{self.base_url}/api/tags")
                response.raise_for_status()
                return [m["name"] for m in response.json().get("models", [])]
        except Exception as exc:
            logger.warning("ollama_list_models_failed", error=str(exc))
            return []

    def generate(self, prompt: str, model: str | None = None) -> str:
        active_model = model or settings.ollama_active_model
        payload = {
            "model": active_model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
        }
        with httpx.Client(timeout=settings.ollama_timeout) as client:
            response = client.post(f"{self.base_url}/api/generate", json=payload)
            response.raise_for_status()
            return response.json().get("response", "")


# ---------------------------------------------------------------------------
# Structured AI analysis - UPDATED FOR MANUFACTURER PRODUCTS
# ---------------------------------------------------------------------------
_ANALYSIS_PROMPT_TEMPLATE = """You are a Government Tender Intelligence System AI. Analyze the following tender against the available manufacturer products.

We are a DISTRIBUTOR - we don't manufacture products ourselves. We source from our network of manufacturers.

TENDER:
Title: {title}
Description: {description}
Department: {department}
State: {state}
Category: {category}
EMD Amount: {emd}
Closing Date: {closing_date}
Estimated Value: {estimated_value}

TENDER DOCUMENT EXTRACTS (RAG CONTEXT):
{document_context}

AVAILABLE MANUFACTURER PRODUCTS (our supply network):
{products_json}

IMPORTANT: When evaluating matching products, consider:
1. Product name similarity to tender requirements
2. Category match
3. Technical specifications mentioned in tender
4. We can source from multiple manufacturers
5. If we don't have exact match, note what's missing

Respond ONLY with a valid JSON object using exactly this structure:
{
  "summary": "2-3 sentence summary of the tender",
  "matching_products": [
    {"product_name": "Product Name", "manufacturer": "Manufacturer Name", "match_reason": "Why this matches"},
    ...
  ],
  "missing_products": ["item tender needs but we don't have"],
  "eligibility": "Brief eligibility requirements from tender",
  "required_certificates": ["ISO 9001", "MSME", "etc."],
  "emd_amount": 50000.0,
  "suitability_score": 0.85,
  "risk_level": "low|medium|high",
  "risk_analysis": "Brief risk assessment",
  "recommendation": "GO|REVIEW|NO-GO with 1 sentence reason",
  "keyword_matches": ["keyword1", "keyword2", ...] (extracted from tender document)
}"""


class TenderAnalysisService:
    """Orchestrates AI analysis using Ollama with structured JSON output."""

    def __init__(self) -> None:
        self.provider = OllamaProvider()

    def analyze(
        self,
        tender: dict[str, Any],
        manufacturer_products: list[dict[str, Any]],
        model: str | None = None,
    ) -> dict[str, Any]:
        """Analyze tender against manufacturer products."""
        doc_context = ""
        doc_path = tender.get("local_document_path")
        if doc_path and os.path.exists(doc_path):
            try:
                doc_context = self._extract_relevant_context(doc_path, manufacturer_products)
            except Exception as e:
                logger.warning("pdf_extraction_failed", error=str(e))

        # Build product list JSON
        products_json = json.dumps(manufacturer_products[:50], ensure_ascii=False, indent=2)

        prompt = _ANALYSIS_PROMPT_TEMPLATE.format(
            title=tender.get("title", ""),
            description=(tender.get("description") or "")[:1500],
            department=tender.get("department") or "Not specified",
            state=tender.get("state") or "Not specified",
            category=tender.get("category") or "Not specified",
            emd=tender.get("emd_amount") or "Not specified",
            estimated_value=tender.get("estimated_value") or "Not specified",
            closing_date=tender.get("closing_date") or "Not specified",
            document_context=doc_context or "No document available.",
            products_json=products_json,
        )

        try:
            raw = self.provider.generate(prompt, model=model)
            parsed = self._extract_json(raw)
            parsed["ai_success"] = True
            parsed["model_used"] = model or settings.ollama_active_model
            parsed["raw_response"] = raw
            logger.info("ai_analysis_success", tender_title=tender.get("title"))
            return parsed
        except Exception as exc:
            logger.warning("ai_analysis_failed", error=str(exc), tender_title=tender.get("title"))
            return self._fallback_analysis(tender, manufacturer_products)

    def _extract_relevant_context(self, pdf_path: str, manufacturer_products: list[dict[str, Any]]) -> str:
        """Extract relevant text windows from PDF around product keywords."""
        with open(pdf_path, "rb") as f:
            pdf = pypdf.PdfReader(f)
            text_parts = []
            # Read first 10 pages for context
            for i in range(min(10, len(pdf.pages))):
                text = pdf.pages[i].extract_text() or ""
                if text:
                    text_parts.append(text)
            full_text = " ".join(text_parts)

        if not full_text:
            return ""

        # Build keyword list from manufacturer products
        keywords = set()
        for product in manufacturer_products:
            name = product.get("name", "").lower()
            keywords.update([w for w in name.split() if len(w) > 3])
            cat = product.get("category", "").lower()
            if cat:
                keywords.add(cat)
            brand = product.get("brand", "").lower()
            if brand:
                keywords.add(brand)

        # Find context windows around keywords
        words = full_text.split()
        context_chunks = []
        for i, word in enumerate(words):
            if word.lower() in keywords:
                start = max(0, i - 30)
                end = min(len(words), i + 30)
                context_chunks.append(" ".join(words[start:end]))
                if len(context_chunks) > 8:
                    break

        if context_chunks:
            return "\n...\n".join(context_chunks)

        # Fallback: first 2000 chars
        return full_text[:2000]

    def _extract_json(self, text: str) -> dict[str, Any]:
        """Extract JSON from LLM response, handling markdown code blocks."""
        text = text.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            return json.loads(text[start:end])
        raise ValueError("No JSON object found in response")

    def _fallback_analysis(
        self, tender: dict[str, Any], manufacturer_products: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Keyword-based fallback when Ollama is unavailable."""
        tender_text = f"{tender.get('title', '')} {tender.get('description', '')}".lower()
        tender_words = set(w for w in tender_text.split() if len(w) > 3)

        matching = []
        all_keywords = set()

        for product in manufacturer_products:
            p_name = product.get("name", "").lower()
            p_cat = product.get("category", "").lower()
            p_brand = product.get("brand", "").lower()
            p_words = set(w for w in f"{p_name} {p_cat} {p_brand}".split() if len(w) > 3)

            if p_words & tender_words:
                matching.append({
                    "product_name": product.get("name", ""),
                    "manufacturer": product.get("manufacturer", ""),
                    "match_reason": f"Keyword overlap: {', '.join(sorted(p_words & tender_words)[:3])}"
                })
            all_keywords.update(p_words & tender_words)

        score = round(min(0.95, 0.2 + len(matching) * 0.1), 2)
        risk = "low" if score >= 0.7 else "medium" if score >= 0.4 else "high"

        return {
            "summary": f"Offline analysis: {len(matching)} matching products found from {len(manufacturer_products)} available manufacturer products. Tender {'highly' if score >= 0.7 else 'moderately' if score >= 0.5 else 'weakly'} aligned with supply network.",
            "matching_products": matching[:10],
            "missing_products": [],
            "eligibility": "Check tender document for specific eligibility criteria",
            "required_certificates": ["ISO 9001", "MSME", "GST Registration"],
            "emd_amount": tender.get("emd_amount"),
            "suitability_score": score,
            "risk_level": risk,
            "risk_analysis": "Risk assessment based on keyword matching only. Manual review recommended.",
            "recommendation": "REVIEW" if score >= 0.5 else "NO-GO",
            "keyword_matches": list(all_keywords)[:20],
            "ai_success": False,
            "model_used": "offline-fallback",
            "raw_response": "",
        }