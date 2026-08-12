"""
Inventory matching service using ChromaDB + sentence-transformers with
keyword-based fallback when vector stack is unavailable.
"""
from __future__ import annotations

import json
import math
import re
from typing import Any

from ...core.config import settings
from ...core.logging_config import get_logger

logger = get_logger(__name__)


class VectorStoreService:
    """ChromaDB-backed vector store for semantic inventory search."""

    def __init__(self) -> None:
        self._available = False
        self.client = None
        self.collection = None
        self.embedding_model = None
        self._init()

    def _init(self) -> None:
        try:
            import chromadb
            from sentence_transformers import SentenceTransformer

            self.client = chromadb.PersistentClient(path=settings.vector_db_path)
            self.collection = self.client.get_or_create_collection(
                "inventory",
                metadata={"hnsw:space": "cosine"},
            )
            self.embedding_model = SentenceTransformer(settings.embedding_model)
            self._available = True
            logger.info("vector_store_initialized", model=settings.embedding_model)
        except ImportError:
            logger.warning("vector_store_unavailable", reason="chromadb or sentence_transformers not installed")
        except Exception as exc:
            logger.warning("vector_store_init_failed", error=str(exc))

    @property
    def is_available(self) -> bool:
        return self._available

    def clear(self) -> None:
        if not self._available:
            return
        try:
            self.client.delete_collection("inventory")
            self.collection = self.client.get_or_create_collection(
                "inventory", metadata={"hnsw:space": "cosine"}
            )
        except Exception as exc:
            logger.error("vector_store_clear_failed", error=str(exc))

    def index_items(self, items: list[dict[str, Any]]) -> None:
        if not self._available:
            return
        if not items:
            return
        try:
            docs = [f"{item.get('name', '')} {item.get('description', '')}" for item in items]
            ids = [str(item["id"]) for item in items]
            metadatas = [{"name": item.get("name", ""), "id": item.get("id")} for item in items]
            embeddings = self.embedding_model.encode(docs, convert_to_numpy=True).tolist()
            # Upsert in batches of 500
            batch_size = 500
            for i in range(0, len(docs), batch_size):
                self.collection.upsert(
                    documents=docs[i:i+batch_size],
                    embeddings=embeddings[i:i+batch_size],
                    ids=ids[i:i+batch_size],
                    metadatas=metadatas[i:i+batch_size],
                )
            logger.info("vector_store_indexed", count=len(items))
        except Exception as exc:
            logger.error("vector_store_index_failed", error=str(exc))

    def search(self, query: str, top_k: int = 10) -> list[dict[str, Any]]:
        if not self._available:
            return []
        try:
            n_results = min(top_k, self.collection.count())
            if n_results == 0:
                return []
            embedding = self.embedding_model.encode([query], convert_to_numpy=True).tolist()[0]
            results = self.collection.query(
                query_embeddings=[embedding],
                n_results=n_results,
                include=["documents", "metadatas", "distances"],
            )
            items = []
            for doc, meta, dist in zip(
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0],
            ):
                items.append({
                    "id": meta.get("id"),
                    "name": meta.get("name"),
                    "text": doc,
                    "similarity": round(1 - dist, 4),
                })
            return items
        except Exception as exc:
            logger.error("vector_store_search_failed", error=str(exc))
            return []


class InventoryMatchingService:
    """Keyword-based fallback matching (TF-IDF cosine similarity)."""

    def _normalize(self, text: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()

    def _tokenize(self, text: str) -> list[str]:
        return [t for t in self._normalize(text).split() if len(t) > 2]

    def _cosine_similarity(self, text_a: str, text_b: str) -> float:
        tokens_a = self._tokenize(text_a)
        tokens_b = self._tokenize(text_b)
        if not tokens_a or not tokens_b:
            return 0.0
        freq_a: dict[str, int] = {}
        freq_b: dict[str, int] = {}
        for t in tokens_a:
            freq_a[t] = freq_a.get(t, 0) + 1
        for t in tokens_b:
            freq_b[t] = freq_b.get(t, 0) + 1
        shared = set(freq_a) & set(freq_b)
        if not shared:
            return 0.0
        numerator = sum(freq_a[t] * freq_b[t] for t in shared)
        norm_a = math.sqrt(sum(v * v for v in freq_a.values()))
        norm_b = math.sqrt(sum(v * v for v in freq_b.values()))
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return round(numerator / (norm_a * norm_b), 4)

    def match_items_to_tenders(
        self,
        inventory_items: list[dict[str, Any]],
        tenders: list[dict[str, Any]],
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        matches: list[dict[str, Any]] = []
        for tender in tenders:
            tender_text = f"{tender.get('title', '')} {tender.get('description', '')}"
            scored: list[dict[str, Any]] = []
            for item in inventory_items:
                item_text = f"{item.get('name', '')} {item.get('description', '')}"
                score = self._cosine_similarity(item_text, tender_text)
                if score > 0:
                    scored.append({"item": item, "score": score})
            if scored:
                scored.sort(key=lambda x: x["score"], reverse=True)
                best = scored[0]["score"]
                matches.append({
                    "tender": tender,
                    "score": round(best, 3),
                    "matched_items": [s["item"] for s in scored if s["score"] >= max(0.1, best - 0.1)],
                })
        matches.sort(key=lambda x: x["score"], reverse=True)
        return matches[:top_k]
