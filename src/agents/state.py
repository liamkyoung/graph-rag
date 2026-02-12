"""LangGraph state schema for the query pipeline."""
from __future__ import annotations

from typing import Annotated, Optional
from typing_extensions import TypedDict


class QueryState(TypedDict):
    # Input
    question: str
    codebase_id: Optional[str]

    # Planning output
    query_type: str          # "STRUCTURAL" | "SEMANTIC" | "HYBRID"
    needs_graph: bool
    keywords: list[str]

    # Retrieval results
    vector_results: list[dict]
    bm25_results: list[dict]
    graph_results: list[dict]
    merged_results: list[dict]

    # Context
    context: str

    # Output
    answer: str
    sources: list[str]
