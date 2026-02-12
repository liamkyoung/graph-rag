"""LangGraph node: graph-based retrieval."""
from __future__ import annotations

import asyncio
import logging

from .state import QueryState

logger = logging.getLogger(__name__)


def make_graph_retrieval_node(graph_retriever):
    """Factory: create a graph retrieval node bound to a retriever instance."""

    async def retrieve_graph(state: QueryState) -> QueryState:
        if not state.get("needs_graph") or graph_retriever is None:
            return {**state, "graph_results": []}
        try:
            results = await graph_retriever.retrieve(
                state["question"],
                codebase_id=state.get("codebase_id"),
            )
        except Exception as e:
            logger.warning("Graph retrieval error: %s", e)
            results = []
        return {**state, "graph_results": results}

    return retrieve_graph
