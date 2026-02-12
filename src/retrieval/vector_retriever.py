"""Vector semantic search using ChromaDB."""
from __future__ import annotations

import logging
from typing import Optional

from src.embeddings.base_embedder import BaseEmbedder
from src.storage.chroma_store import ChromaStore

logger = logging.getLogger(__name__)


class VectorRetriever:
    def __init__(self, chroma: ChromaStore, embedder: BaseEmbedder):
        self.chroma = chroma
        self.embedder = embedder

    async def retrieve(
        self,
        query: str,
        n_results: int = 20,
        codebase_id: Optional[str] = None,
    ) -> list[dict]:
        embedding = await self.embedder.embed_query(query)
        results = self.chroma.query_chunks(embedding, n_results=n_results, codebase_id=codebase_id)
        logger.debug("Vector retriever returned %d results", len(results))
        return results
