"""Hybrid RRF retriever combining vector + BM25 + graph signals."""
from __future__ import annotations

import asyncio
import logging
from typing import Optional

from .bm25_retriever import BM25Retriever
from .graph_retriever import GraphRetriever
from .vector_retriever import VectorRetriever

logger = logging.getLogger(__name__)

RRF_K = 60  # Standard RRF constant
GRAPH_WEIGHT = 1.5  # Graph results weighted higher for structural queries


def _rrf_score(rank: int, weight: float = 1.0) -> float:
    return weight / (RRF_K + rank + 1)


def _is_structural_query(query: str) -> bool:
    """Heuristic: queries about architecture, dependencies, auth → structural."""
    structural_keywords = {
        "auth", "authentication", "authorization", "login", "token", "jwt",
        "flow", "chain", "call", "caller", "dependency", "depend", "import",
        "module", "api", "endpoint", "route", "middleware", "architecture",
        "structure", "inherit", "extends", "implements",
    }
    tokens = set(query.lower().split())
    return bool(tokens & structural_keywords)


class HybridRetriever:
    def __init__(
        self,
        vector_retriever: VectorRetriever,
        bm25_retriever: BM25Retriever,
        graph_retriever: Optional[GraphRetriever] = None,
    ):
        self.vector = vector_retriever
        self.bm25 = bm25_retriever
        self.graph = graph_retriever

    async def retrieve(
        self,
        query: str,
        n_results: int = 15,
        codebase_id: Optional[str] = None,
    ) -> list[dict]:
        is_structural = _is_structural_query(query)

        # Concurrent retrieval from all sources
        tasks = [
            self.vector.retrieve(query, n_results=20, codebase_id=codebase_id),
            self.bm25.retrieve(query, n_results=20),
        ]
        if self.graph:
            tasks.append(self.graph.retrieve(query, n_results=20, codebase_id=codebase_id))

        all_results = await asyncio.gather(*tasks, return_exceptions=True)

        vector_results = all_results[0] if not isinstance(all_results[0], Exception) else []
        bm25_results = all_results[1] if not isinstance(all_results[1], Exception) else []
        graph_results = all_results[2] if len(all_results) > 2 and not isinstance(all_results[2], Exception) else []

        if isinstance(vector_results, Exception):
            logger.warning("Vector retrieval failed: %s", vector_results)
            vector_results = []
        if isinstance(bm25_results, Exception):
            logger.warning("BM25 retrieval failed: %s", bm25_results)
            bm25_results = []

        # RRF fusion
        scores: dict[str, float] = {}
        doc_map: dict[str, dict] = {}

        def update_scores(results: list[dict], weight: float = 1.0):
            for rank, result in enumerate(results):
                # Use content hash as key (dedup by chunk_id if available)
                key = result.get("metadata", {}).get("chunk_id") or result.get("chunk_id") or result["content"][:100]
                scores[key] = scores.get(key, 0.0) + _rrf_score(rank, weight)
                if key not in doc_map:
                    doc_map[key] = result

        graph_weight = GRAPH_WEIGHT if is_structural else 1.0
        update_scores(vector_results, 1.0)
        update_scores(bm25_results, 1.0)
        if graph_results:
            update_scores(graph_results, graph_weight)

        # Sort by fused score
        ranked_keys = sorted(scores.keys(), key=lambda k: scores[k], reverse=True)
        results = []
        for key in ranked_keys[:n_results]:
            doc = doc_map[key].copy()
            doc["rrf_score"] = scores[key]
            results.append(doc)

        logger.debug(
            "Hybrid retriever: v=%d b=%d g=%d → fused=%d",
            len(vector_results), len(bm25_results), len(graph_results), len(results),
        )
        return results
