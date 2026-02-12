"""Ollama-backed embedder with SQLite hash-cache to skip re-embedding."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import sqlite3
from pathlib import Path

import ollama
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import settings
from .base_embedder import BaseEmbedder

logger = logging.getLogger(__name__)

CACHE_DB_PATH = Path("./data/embed_cache.db")


class OllamaEmbedder(BaseEmbedder):
    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        batch_size: int | None = None,
        cache_db: Path | None = None,
    ):
        self.model = model or settings.ollama_embed_model
        self.base_url = base_url or settings.ollama_base_url
        self.batch_size = batch_size or settings.embed_batch_size
        self._client = ollama.AsyncClient(host=self.base_url)
        self._cache_db = cache_db or CACHE_DB_PATH
        self._init_cache()

    def _init_cache(self):
        self._cache_db.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._cache_db) as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS embed_cache (
                    text_hash TEXT PRIMARY KEY,
                    model TEXT NOT NULL,
                    embedding TEXT NOT NULL
                )"""
            )
            conn.commit()

    def _hash(self, text: str) -> str:
        return hashlib.sha256(f"{self.model}:{text}".encode()).hexdigest()

    def _cache_get(self, text_hash: str) -> list[float] | None:
        with sqlite3.connect(self._cache_db) as conn:
            row = conn.execute(
                "SELECT embedding FROM embed_cache WHERE text_hash = ? AND model = ?",
                (text_hash, self.model),
            ).fetchone()
        if row:
            return json.loads(row[0])
        return None

    def _cache_set_many(self, items: list[tuple[str, list[float]]]):
        with sqlite3.connect(self._cache_db) as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO embed_cache (text_hash, model, embedding) VALUES (?, ?, ?)",
                [(h, self.model, json.dumps(v)) for h, v in items],
            )
            conn.commit()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        results = []
        for text in texts:
            response = await self._client.embeddings(model=self.model, prompt=text)
            results.append(response["embedding"])
        return results

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        hashes = [self._hash(t) for t in texts]
        embeddings: list[list[float] | None] = [None] * len(texts)
        uncached_indices: list[int] = []

        # Check cache
        for i, h in enumerate(hashes):
            cached = self._cache_get(h)
            if cached is not None:
                embeddings[i] = cached
            else:
                uncached_indices.append(i)

        if uncached_indices:
            logger.debug("Embedding %d/%d texts (cache misses)", len(uncached_indices), len(texts))
            # Process in batches with concurrency
            batches = [
                uncached_indices[i:i + self.batch_size]
                for i in range(0, len(uncached_indices), self.batch_size)
            ]

            sem = asyncio.Semaphore(settings.embed_concurrency)

            async def embed_batch_with_sem(batch_indices: list[int]):
                async with sem:
                    batch_texts = [texts[i] for i in batch_indices]
                    batch_vecs = await self._embed_batch(batch_texts)
                    return list(zip(batch_indices, batch_vecs))

            tasks = [embed_batch_with_sem(b) for b in batches]
            batch_results = await asyncio.gather(*tasks)

            to_cache: list[tuple[str, list[float]]] = []
            for results in batch_results:
                for idx, vec in results:
                    embeddings[idx] = vec
                    to_cache.append((hashes[idx], vec))

            if to_cache:
                self._cache_set_many(to_cache)

        return embeddings  # type: ignore[return-value]

    async def embed_query(self, text: str) -> list[float]:
        results = await self.embed([text])
        return results[0]
