"""Registry mapping languages to parser instances."""
from __future__ import annotations

from .base_parser import BaseParser
from .csharp_parser import CSharpParser
from .generic_parser import GenericParser
from .javascript_parser import JavaScriptParser
from .json_parser import JSONParser
from .markdown_parser import MarkdownParser
from .python_parser import PythonParser

_LANGUAGE_MAP: dict[str, BaseParser] = {}
_generic = GenericParser()


def _build_registry() -> dict[str, BaseParser]:
    registry: dict[str, BaseParser] = {}
    for parser_cls in [PythonParser, JavaScriptParser, CSharpParser, JSONParser, MarkdownParser]:
        instance = parser_cls()
        for lang in instance.supported_languages():
            registry[lang] = instance
    return registry


def _get_registry() -> dict[str, BaseParser]:
    global _LANGUAGE_MAP
    if not _LANGUAGE_MAP:
        _LANGUAGE_MAP = _build_registry()
    return _LANGUAGE_MAP


def get_parser(language: str) -> BaseParser:
    """Return the appropriate parser for a language, or the generic fallback."""
    return _get_registry().get(language, _generic)
