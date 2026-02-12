"""Integration tests for the indexing pipeline (no Ollama/Neo4j required)."""
from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

SAMPLE_DIR = Path(__file__).parent.parent / "fixtures" / "sample_codebase"


@pytest.mark.asyncio
async def test_file_walker_on_sample(sample_codebase_path):
    from src.ingestion.file_walker import walk_codebase

    files = list(walk_codebase(sample_codebase_path))
    assert len(files) >= 3

    langs = {lang for _, lang in files}
    assert "python" in langs

    paths = [str(p) for p, _ in files]
    assert any("auth.py" in p for p in paths)
    assert any("api.py" in p for p in paths)
    assert any("models.py" in p for p in paths)


@pytest.mark.asyncio
async def test_parse_all_sample_files(sample_codebase_path):
    from src.ingestion.file_walker import walk_codebase
    from src.ingestion.parsers.parser_registry import get_parser

    for path, lang in walk_codebase(sample_codebase_path):
        parser = get_parser(lang)
        result = parser.parse(path)
        assert result is not None
        assert result.line_count >= 0
        # No unhandled exceptions


@pytest.mark.asyncio
async def test_chunk_all_sample_files(sample_codebase_path):
    from src.ingestion.chunkers.ast_chunker import ASTChunker
    from src.ingestion.file_walker import walk_codebase
    from src.ingestion.parsers.parser_registry import get_parser

    chunker = ASTChunker(codebase_id="test")
    total_chunks = 0

    for path, lang in walk_codebase(sample_codebase_path):
        parser = get_parser(lang)
        result = parser.parse(path)
        result.relative_path = str(path.relative_to(sample_codebase_path))
        chunks = chunker.chunk(result)
        total_chunks += len(chunks)

    assert total_chunks > 5, f"Expected >5 chunks, got {total_chunks}"


@pytest.mark.asyncio
async def test_bm25_index_and_search(sample_codebase_path):
    from src.ingestion.chunkers.ast_chunker import ASTChunker
    from src.ingestion.file_walker import walk_codebase
    from src.ingestion.parsers.parser_registry import get_parser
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

        results = bm25.search("authentication login password", n_results=5)
        assert len(results) > 0

        results = bm25.search("verify token jwt", n_results=5)
        assert len(results) > 0


@pytest.mark.asyncio
async def test_context_builder(sample_codebase_path):
    from src.ingestion.chunkers.ast_chunker import ASTChunker
    from src.ingestion.file_walker import walk_codebase
    from src.ingestion.parsers.parser_registry import get_parser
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

        results = bm25.search("authentication", n_results=5)
        context = build_context(results)

        assert len(context) > 0
        assert "```" in context  # Should have code fences
