"""Unit tests for language parsers."""
from pathlib import Path

import pytest

from src.ingestion.parsers.python_parser import PythonParser
from src.ingestion.parsers.parser_registry import get_parser


def test_python_parser_functions(sample_auth_path):
    parser = PythonParser()
    result = parser.parse(sample_auth_path)

    assert result.language == "python"
    assert result.line_count > 0
    assert result.parse_error is None

    func_names = [f.name for f in result.functions]
    assert "hash_password" in func_names
    assert "verify_password" in func_names
    assert "create_token" in func_names
    assert "login" in func_names


def test_python_parser_classes(sample_auth_path):
    parser = PythonParser()
    result = parser.parse(sample_auth_path)
    class_names = [c.name for c in result.classes]
    assert "AuthMiddleware" in class_names


def test_python_parser_imports(sample_auth_path):
    parser = PythonParser()
    result = parser.parse(sample_auth_path)
    assert len(result.imports) > 0
    modules = [i.module for i in result.imports]
    assert any("hashlib" in m for m in modules)


def test_parser_registry_python():
    parser = get_parser("python")
    assert "python" in parser.supported_languages()


def test_parser_registry_fallback():
    parser = get_parser("cobol")
    # Should return generic parser
    from src.ingestion.parsers.generic_parser import GenericParser
    assert isinstance(parser, GenericParser)


def test_python_parser_models(sample_models_path):
    parser = PythonParser()
    result = parser.parse(sample_models_path)
    class_names = [c.name for c in result.classes]
    assert "User" in class_names
    assert "Post" in class_names


def test_python_parser_methods(sample_models_path):
    parser = PythonParser()
    result = parser.parse(sample_models_path)
    user_cls = next(c for c in result.classes if c.name == "User")
    method_names = [m.name for m in user_cls.methods]
    assert "__repr__" in method_names
