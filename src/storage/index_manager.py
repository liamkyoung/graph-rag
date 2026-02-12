"""Orchestrates parallel writes to ChromaDB + BM25."""
from __future__ import annotations

import asyncio
import logging
from typing import Optional

from src.embeddings.base_embedder import BaseEmbedder
from src.ingestion.models import CodeChunk
from .bm25_index import BM25Index
from .chroma_store import ChromaStore

logger = logging.getLogger(__name__)


class IndexManager:
    def __init__(
        self,
        chroma: ChromaStore,
        bm25: BM25Index,
        embedder: BaseEmbedder,
    ):
        self.chroma = chroma
        self.bm25 = bm25
        self.embedder = embedder

    async def index_chunks(self, chunks: list[CodeChunk], codebase_id: str):
        """Embed chunks and write to all stores in parallel."""
        if not chunks:
            return

        logger.info("Indexing %d chunks for codebase '%s'", len(chunks), codebase_id)

        # Embed all chunks
        texts = [c.content for c in chunks]
        embeddings = await self.embedder.embed(texts)

        # Parallel writes
        await asyncio.gather(
            asyncio.to_thread(self._write_chroma, chunks, embeddings),
            asyncio.to_thread(self._write_bm25, chunks, codebase_id),
        )
        logger.info("Indexed %d chunks into chroma + bm25", len(chunks))

    def _write_chroma(self, chunks: list[CodeChunk], embeddings: list[list[float]]):
        self.chroma.add_chunks(chunks, embeddings)

    def _write_bm25(self, chunks: list[CodeChunk], codebase_id: str):
        self.bm25.add_chunks(chunks, codebase_id)
