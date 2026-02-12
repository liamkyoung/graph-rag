"""Unit tests for hybrid retriever and RRF fusion."""
import pytest

from src.retrieval.hybrid_retriever import _rrf_score, _is_structural_query, HybridRetriever
from src.retrieval.context_builder import build_context


def test_rrf_score_decreasing():
    scores = [_rrf_score(i) for i in range(10)]
    for i in range(1, len(scores)):
        assert scores[i] < scores[i - 1], "RRF scores should decrease with rank"


def test_rrf_weight():
    score_1x = _rrf_score(0, weight=1.0)
    score_15x = _rrf_score(0, weight=1.5)
    assert abs(score_15x / score_1x - 1.5) < 0.01


def test_is_structural_query():
    assert _is_structural_query("How does authentication work?")
    assert _is_structural_query("What does the login function call?")
    assert _is_structural_query("Show me the auth flow")
    assert not _is_structural_query("What is 2 + 2?")


def test_is_semantic_query():
    assert not _is_structural_query("Show me an example of usage")


def test_build_context_dedup():
    results = [
        {
            "content": "def foo(): pass",
            "metadata": {
                "chunk_id": "abc123",
                "file_path": "foo.py",
                "start_line": 1,
                "end_line": 3,
                "language": "python",
            },
        },
        {
            "content": "def foo(): pass",
            "metadata": {
                "chunk_id": "abc123",
                "file_path": "foo.py",
                "start_line": 1,
                "end_line": 3,
                "language": "python",
            },
        },
    ]
    context = build_context(results)
    # Should appear only once
    assert context.count("def foo(): pass") == 1


def test_build_context_sorts_by_file():
    results = [
        {
            "content": "code in b.py",
            "metadata": {
                "chunk_id": "b1",
                "file_path": "b.py",
                "start_line": 1,
                "end_line": 5,
                "language": "python",
            },
        },
        {
            "content": "code in a.py",
            "metadata": {
                "chunk_id": "a1",
                "file_path": "a.py",
                "start_line": 1,
                "end_line": 5,
                "language": "python",
            },
        },
    ]
    context = build_context(results)
    pos_a = context.find("a.py")
    pos_b = context.find("b.py")
    assert pos_a < pos_b, "Files should be sorted alphabetically"


def test_build_context_empty():
    assert build_context([]) == ""


def test_build_context_truncation():
    # Create many large results
    results = [
        {
            "content": "x" * 1000,
            "metadata": {
                "chunk_id": f"chunk{i}",
                "file_path": f"file{i}.py",
                "start_line": 1,
                "end_line": 10,
                "language": "python",
            },
        }
        for i in range(100)
    ]
    context = build_context(results, max_chars=5000)
    assert len(context) <= 5500  # Some buffer for formatting overhead
