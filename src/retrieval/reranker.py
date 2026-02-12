"""Cross-encoder reranker (optional, gated by ENABLE_RERANKER=true)."""
from __future__ import annotations

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from config.settings import settings

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=1)
_model = None


def _load_model():
    global _model
    if _model is None:
        from sentence_transformers import CrossEncoder
        logger.info("Loading reranker: cross-encoder/ms-marco-MiniLM-L-6-v2")
        _model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", max_length=512)
    return _model


def _rerank_sync(query: str, docs: list[str]) -> list[float]:
    model = _load_model()
    pairs = [(query, doc) for doc in docs]
    scores = model.predict(pairs)
    return scores.tolist()


async def rerank(
    query: str,
    results: list[dict],
    top_k: int = 8,
) -> list[dict]:
    """Rerank results using cross-encoder. Returns top_k results."""
    if not settings.enable_reranker or not results:
        return results[:top_k]

    try:
        docs = [r["content"] for r in results]
        loop = asyncio.get_event_loop()
        scores = await loop.run_in_executor(_executor, _rerank_sync, query, docs)

        reranked = sorted(
            zip(results, scores),
            key=lambda x: x[1],
            reverse=True,
        )
        output = []
        for doc, score in reranked[:top_k]:
            doc = doc.copy()
            doc["rerank_score"] = float(score)
            output.append(doc)
        return output
    except Exception as e:
        logger.warning("Reranker failed, returning original order: %s", e)
        return results[:top_k]
