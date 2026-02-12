"""Integration tests for query pipeline (mocks Ollama and ChromaDB)."""
from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.agents.query_planner import classify_query


def test_classify_auth_query():
    qtype, needs_graph, keywords = classify_query("How does authentication work?")
    assert qtype in ("STRUCTURAL", "HYBRID")
    assert needs_graph is True


def test_classify_semantic_query():
    qtype, needs_graph, keywords = classify_query("What does the User class do?")
    assert isinstance(qtype, str)


def test_classify_dependency_query():
    qtype, needs_graph, keywords = classify_query("What does login depend on?")
    assert needs_graph is True


@pytest.mark.asyncio
async def test_hybrid_retriever_with_bm25_only(sample_codebase_path):
    """Test hybrid retriever using only BM25 (no Ollama needed)."""
    from src.ingestion.chunkers.ast_chunker import ASTChunker
    from src.ingestion.file_walker import walk_codebase
    from src.ingestion.parsers.parser_registry import get_parser
    from src.retrieval.bm25_retriever import BM25Retriever
    from src.retrieval.context_builder import build_context
    from src.storage.bm25_index import BM25Index
    import tempfile

    chunker = ASTChunker(codebase_id="test")
    all_chunks = []

    for path, lang in walk_codebase(sample_codebase_path):
        parser = get_parser(lang)
        result = parser.parse(path)
        result.relative_path = str(path.relative_to(sample_codebase_path))
        all_chunks.extend(chunker.chunk(result))

    with tempfile.TemporaryDirectory() as tmpdir:
        bm25 = BM25Index(index_dir=Path(tmpdir))
        bm25.build(all_chunks, "test")
        retriever = BM25Retriever(bm25)

        results = await retriever.retrieve("authentication token login")
        assert len(results) > 0

        context = build_context(results)
        assert "authentication" in context.lower() or "token" in context.lower() or "login" in context.lower()
