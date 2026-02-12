"""Tree-sitter based JSON parser.

Extracts top-level keys and their string/array/object values for use
in semantic search. Particularly useful for package.json, tsconfig.json,
API response schemas, OpenAPI specs, etc.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from ..models import ImportInfo, ParseResult
from .base_parser import BaseParser

logger = logging.getLogger(__name__)

# Keys in package.json / pyproject.toml / *.json we care about for dependency context
DEPENDENCY_KEYS = {"dependencies", "devDependencies", "peerDependencies",
                   "optionalDependencies", "requires", "packages"}


def _try_json_parser():
    try:
        import tree_sitter_languages
        return tree_sitter_languages.get_parser("json")
    except Exception:
        return None


def _get_text(node, source: bytes) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _unquote(s: str) -> str:
    return s.strip("\"'")


class JSONParser(BaseParser):
    def __init__(self):
        self._parser = _try_json_parser()

    def supported_languages(self) -> list[str]:
        return ["json"]

    def parse(self, path: Path) -> ParseResult:
        try:
            source_bytes = path.read_bytes()
            source_str = source_bytes.decode("utf-8", errors="replace")
        except OSError as e:
            return ParseResult(
                file_path=str(path), relative_path=path.name,
                language="json", line_count=0, parse_error=str(e),
            )

        line_count = len(source_str.splitlines())
        result = ParseResult(
            file_path=str(path), relative_path=path.name,
            language="json", line_count=line_count,
            raw_content=source_str, module_name=path.stem,
        )

        if self._parser is None:
            return result  # Raw text fallback — BM25 will handle it

        try:
            tree = self._parser.parse(source_bytes)
            self._walk(tree.root_node, source_bytes, result)
        except Exception as e:
            logger.warning("JSON parse error for %s: %s", path, e)
        return result

    def _walk(self, node, source: bytes, result: ParseResult):
        """Walk the JSON document and extract top-level pairs."""
        if node.type != "document":
            return
        for child in node.children:
            if child.type == "object":
                self._extract_object(child, source, result, depth=0)

    def _extract_object(self, node, source: bytes, result: ParseResult, depth: int):
        for child in node.children:
            if child.type == "pair":
                key_node = child.child_by_field_name("key")
                val_node = child.child_by_field_name("value")
                if not key_node or not val_node:
                    continue
                key = _unquote(_get_text(key_node, source))

                # Extract package dependencies as ImportInfo
                if depth == 0 and key in DEPENDENCY_KEYS and val_node.type == "object":
                    for dep_pair in val_node.children:
                        if dep_pair.type == "pair":
                            dep_key = dep_pair.child_by_field_name("key")
                            dep_val = dep_pair.child_by_field_name("value")
                            if dep_key:
                                pkg = _unquote(_get_text(dep_key, source))
                                version = _unquote(_get_text(dep_val, source)) if dep_val else ""
                                result.imports.append(ImportInfo(
                                    module=pkg,
                                    alias=version,
                                    line=dep_pair.start_point[0] + 1,
                                ))

                # Recurse one level for nested objects
                if depth < 1 and val_node.type == "object":
                    self._extract_object(val_node, source, result, depth + 1)
