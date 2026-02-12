"""Query classification: STRUCTURAL / SEMANTIC / HYBRID."""
from __future__ import annotations

import re

from .state import QueryState

STRUCTURAL_PATTERNS = [
    r"\b(auth|authentication|authorization|login|logout|token|jwt|oauth)\b",
    r"\b(call|caller|callee|calls|invokes?|depends?)\b",
    r"\b(import|dependency|module|package|inherit|extends|implement)\b",
    r"\b(flow|chain|trace|path|route|endpoint|middleware|api)\b",
    r"\b(architecture|structure|design|pattern)\b",
    r"\b(how does .* work|how is .* implemented|where is .* defined)\b",
]

SEMANTIC_PATTERNS = [
    r"\b(what does|explain|describe|summarize)\b",
    r"\b(example|usage|documentation|docstring)\b",
    r"\b(similar to|like|related)\b",
]


def classify_query(question: str) -> tuple[str, bool, list[str]]:
    """Return (query_type, needs_graph, keywords)."""
    lower = question.lower()
    keywords = re.findall(r"\b[a-z][a-z0-9_]{2,}\b", lower)

    structural_score = sum(
        1 for p in STRUCTURAL_PATTERNS if re.search(p, lower)
    )
    semantic_score = sum(
        1 for p in SEMANTIC_PATTERNS if re.search(p, lower)
    )

    if structural_score >= 2 or (structural_score >= 1 and semantic_score == 0):
        query_type = "STRUCTURAL"
        needs_graph = True
    elif semantic_score >= 2 or (semantic_score >= 1 and structural_score == 0):
        query_type = "SEMANTIC"
        needs_graph = False
    else:
        query_type = "HYBRID"
        needs_graph = structural_score > 0

    return query_type, needs_graph, keywords[:10]


def plan_query_node(state: QueryState) -> QueryState:
    """LangGraph node: classify the query and set planning fields."""
    query_type, needs_graph, keywords = classify_query(state["question"])
    return {
        **state,
        "query_type": query_type,
        "needs_graph": needs_graph,
        "keywords": keywords,
        "vector_results": [],
        "bm25_results": [],
        "graph_results": [],
        "merged_results": [],
        "context": "",
        "answer": "",
        "sources": [],
    }
