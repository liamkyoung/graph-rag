"""BM25 keyword search retriever."""
from __future__ import annotations

import logging

from src.storage.bm25_index import BM25Index

logger = logging.getLogger(__name__)


class BM25Retriever:
    def __init__(self, bm25: BM25Index):
        self.bm25 = bm25

    async def retrieve(self, query: str, n_results: int = 20) -> list[dict]:
        results = self.bm25.search(query, n_results=n_results)
        logger.debug("BM25 retriever returned %d results", len(results))
        return results
