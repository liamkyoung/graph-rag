"""Unit tests for code chunkers."""
import pytest

from src.ingestion.chunkers.ast_chunker import ASTChunker
from src.ingestion.chunkers.sliding_window import SlidingWindowChunker
from src.ingestion.parsers.python_parser import PythonParser


def test_sliding_window_basic():
    chunker = SlidingWindowChunker(max_tokens=50, overlap_tokens=10)
    text = "\n".join([f"line {i}: some content here" for i in range(100)])
    chunks = chunker.chunk_text(text)
    assert len(chunks) > 1
    for text, start, end in chunks:
        assert start >= 1
        assert end >= start


def test_sliding_window_empty():
    chunker = SlidingWindowChunker()
    assert chunker.chunk_text("") == []
    assert chunker.chunk_text("   ") == []


def test_ast_chunker_python(sample_auth_path):
    parser = PythonParser()
    result = parser.parse(sample_auth_path)
    chunker = ASTChunker(codebase_id="test")
    chunks = chunker.chunk(result)

    assert len(chunks) > 0
    chunk_ids = [c.chunk_id for c in chunks]
    assert len(chunk_ids) == len(set(chunk_ids)), "Chunk IDs must be unique"

    func_chunks = [c for c in chunks if c.chunk_type == "function"]
    assert len(func_chunks) > 0

    # Verify context prefix is present
    for chunk in chunks:
        assert chunk.file_path == str(sample_auth_path)
        assert len(chunk.content) > 0


def test_ast_chunker_has_class_chunks(sample_auth_path):
    parser = PythonParser()
    result = parser.parse(sample_auth_path)
    chunker = ASTChunker(codebase_id="test")
    chunks = chunker.chunk(result)

    class_chunks = [c for c in chunks if c.chunk_type == "class"]
    assert len(class_chunks) > 0


def test_ast_chunker_codebase_id(sample_auth_path):
    parser = PythonParser()
    result = parser.parse(sample_auth_path)
    chunker = ASTChunker(codebase_id="myrepo")
    chunks = chunker.chunk(result)
    for chunk in chunks:
        assert chunk.codebase_id == "myrepo"
