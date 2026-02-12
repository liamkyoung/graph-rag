"""Async Ollama client with streaming support."""
from __future__ import annotations

import asyncio
import logging
from typing import AsyncIterator, Optional

import ollama
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import settings

logger = logging.getLogger(__name__)


class OllamaClient:
    def __init__(
        self,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        self.model = model or settings.ollama_llm_model
        self._client = ollama.AsyncClient(host=base_url or settings.ollama_base_url)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=15))
    async def complete(self, prompt: str, system: Optional[str] = None) -> str:
        """Single-shot completion."""
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        response = await self._client.chat(model=self.model, messages=messages, stream=False)
        return response["message"]["content"]

    async def stream_chat(
        self,
        messages: list[dict],
        system: Optional[str] = None,
    ) -> AsyncIterator[str]:
        """Stream chat tokens."""
        full_messages = []
        if system:
            full_messages.append({"role": "system", "content": system})
        full_messages.extend(messages)

        async for chunk in await self._client.chat(
            model=self.model,
            messages=full_messages,
            stream=True,
        ):
            token = chunk.get("message", {}).get("content", "")
            if token:
                yield token

    async def health_check(self) -> bool:
        """Quick health check — attempt a minimal generation."""
        try:
            await self._client.chat(
                model=self.model,
                messages=[{"role": "user", "content": "Hi"}],
                options={"num_predict": 1},
                stream=False,
            )
            return True
        except Exception as e:
            logger.warning("Ollama health check failed: %s", e)
            return False
