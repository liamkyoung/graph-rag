"""HuggingFace sentence-transformers embedder (GraphCodeBERT optional upgrade)."""
from __future__ import annotations

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor

from .base_embedder import BaseEmbedder

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=2)


class HFEmbedder(BaseEmbedder):
    """Wraps sentence-transformers for synchronous model inference in a thread pool."""

    DEFAULT_MODEL = "microsoft/graphcodebert-base"

    def __init__(self, model_name: str | None = None):
        self.model_name = model_name or self.DEFAULT_MODEL
        self._model = None

    def _load_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            logger.info("Loading HF model: %s", self.model_name)
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def _encode_sync(self, texts: list[str]) -> list[list[float]]:
        model = self._load_model()
        embeddings = model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
        return embeddings.tolist()

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(_executor, self._encode_sync, texts)

    async def embed_query(self, text: str) -> list[float]:
        results = await self.embed([text])
        return results[0]
