"""Unit tests for graph extractor."""
from pathlib import Path
import pytest

from src.graph.extractor import extract_nodes_and_edges, extract_call_edges
from src.ingestion.parsers.python_parser import PythonParser

SAMPLE_DIR = Path(__file__).parent.parent / "fixtures" / "sample_codebase"


@pytest.fixture
def auth_parse_result():
    parser = PythonParser()
    return parser.parse(SAMPLE_DIR / "auth.py")


@pytest.fixture
def api_parse_result():
    parser = PythonParser()
    return parser.parse(SAMPLE_DIR / "api.py")


def test_extract_file_node(auth_parse_result):
    result = extract_nodes_and_edges(auth_parse_result, codebase_id="test")
    assert "file_node" in result
    fn = result["file_node"]
    assert fn["language"] == "python"
    assert fn["codebase_id"] == "test"


def test_extract_function_nodes(auth_parse_result):
    result = extract_nodes_and_edges(auth_parse_result, codebase_id="test")
    func_names = [f["name"] for f in result["function_nodes"]]
    assert "hash_password" in func_names
    assert "login" in func_names
    assert "create_token" in func_names


def test_extract_class_nodes(auth_parse_result):
    result = extract_nodes_and_edges(auth_parse_result, codebase_id="test")
    class_names = [c["name"] for c in result["class_nodes"]]
    assert "AuthMiddleware" in class_names


def test_extract_relationships(auth_parse_result):
    result = extract_nodes_and_edges(auth_parse_result, codebase_id="test")
    rel_types = {r["rel_type"] for r in result["relationships"]}
    assert "DEFINES_FUNCTION" in rel_types
    assert "DEFINES_CLASS" in rel_types


def test_extract_call_edges(auth_parse_result, api_parse_result):
    results = [auth_parse_result, api_parse_result]
    edges = extract_call_edges(results, codebase_id="test")
    # Should find some call edges
    assert isinstance(edges, list)
    for edge in edges:
        assert edge["rel_type"] == "CALLS"
        assert "from_val" in edge
        assert "to_val" in edge


def test_qualified_names_include_codebase_id(auth_parse_result):
    result = extract_nodes_and_edges(auth_parse_result, codebase_id="myrepo")
    for fn in result["function_nodes"]:
        assert fn["qualified_name"].startswith("myrepo:")
