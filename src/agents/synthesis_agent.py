"""LangGraph node: final answer synthesis."""
from __future__ import annotations

import logging
from typing import AsyncIterator

from src.llm.ollama_client import OllamaClient
from src.llm.prompt_templates import SYSTEM_PROMPT, build_user_prompt
from .state import QueryState

logger = logging.getLogger(__name__)


def make_synthesis_node(llm_client: OllamaClient):
    """Factory: create a synthesis node bound to an LLM client."""

    async def synthesize(state: QueryState) -> QueryState:
        question = state["question"]
        context = state.get("context", "")
        is_structural = state.get("query_type") == "STRUCTURAL"

        if not context:
            answer = "No relevant code context was found for your question."
            return {**state, "answer": answer}

        prompt = build_user_prompt(question, context, is_structural=is_structural)
        try:
            answer = await llm_client.complete(prompt, system=SYSTEM_PROMPT)
        except Exception as e:
            logger.error("LLM synthesis failed: %s", e)
            answer = f"Error generating answer: {e}"

        # Extract file citations from merged results
        sources = list({
            r.get("metadata", {}).get("file_path", "")
            for r in state.get("merged_results", [])
            if r.get("metadata", {}).get("file_path")
        })
        return {**state, "answer": answer, "sources": sources}

    return synthesize


async def stream_synthesis(
    state: QueryState,
    llm_client: OllamaClient,
) -> AsyncIterator[str]:
    """Stream synthesis tokens for SSE responses."""
    question = state["question"]
    context = state.get("context", "")
    is_structural = state.get("query_type") == "STRUCTURAL"

    if not context:
        yield "No relevant code context was found for your question."
        return

    prompt = build_user_prompt(question, context, is_structural=is_structural)
    messages = [{"role": "user", "content": prompt}]
    async for token in llm_client.stream_chat(messages, system=SYSTEM_PROMPT):
        yield token
