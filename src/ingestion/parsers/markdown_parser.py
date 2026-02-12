"""Tree-sitter based Markdown parser.

Extracts sections by heading so each heading+content block becomes a
named chunk — useful for README files, ADR docs, API documentation, etc.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Optional

from ..models import FunctionInfo, ParseResult
from .base_parser import BaseParser

logger = logging.getLogger(__name__)


def _try_md_parser():
    try:
        import tree_sitter_languages
        return tree_sitter_languages.get_parser("markdown")
    except Exception:
        return None


def _get_text(node, source: bytes) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _heading_level(node, source: bytes) -> int:
    """Return 1-6 for ATX headings based on the # prefix."""
    text = _get_text(node, source)
    m = re.match(r"^(#{1,6})\s", text)
    return len(m.group(1)) if m else 1


def _heading_text(node, source: bytes) -> str:
    text = _get_text(node, source)
    return re.sub(r"^#{1,6}\s*", "", text).strip()


class MarkdownParser(BaseParser):
    """Parses Markdown into sections keyed by heading.

    Each section is stored as a FunctionInfo (reusing the model for named
    text blocks), with `name` = heading text and `body` = heading + content.
    This enables semantic search and BM25 to match documentation sections.
    """

    def __init__(self):
        self._parser = _try_md_parser()

    def supported_languages(self) -> list[str]:
        return ["markdown"]

    def parse(self, path: Path) -> ParseResult:
        try:
            source_bytes = path.read_bytes()
            source_str = source_bytes.decode("utf-8", errors="replace")
        except OSError as e:
            return ParseResult(
                file_path=str(path), relative_path=path.name,
                language="markdown", line_count=0, parse_error=str(e),
            )

        line_count = len(source_str.splitlines())
        result = ParseResult(
            file_path=str(path), relative_path=path.name,
            language="markdown", line_count=line_count,
            raw_content=source_str, module_name=path.stem,
        )

        if self._parser is None:
            return result

        try:
            tree = self._parser.parse(source_bytes)
            self._extract_sections(tree.root_node, source_bytes, result)
        except Exception as e:
            logger.warning("Markdown parse error for %s: %s", path, e)
        return result

    def _extract_sections(self, root, source: bytes, result: ParseResult):
        """Group consecutive heading + content nodes into sections."""
        children = list(root.children)
        i = 0
        lines = source.decode("utf-8", errors="replace").splitlines()

        while i < len(children):
            node = children[i]
            if node.type == "atx_heading":
                heading_text = _heading_text(node, source)
                level = _heading_level(node, source)
                start_line = node.start_point[0] + 1
                end_line = node.end_point[0] + 1

                # Collect content paragraphs/lists immediately after this heading,
                # stopping at ANY subsequent heading (each heading = one chunk).
                body_parts = [_get_text(node, source)]
                j = i + 1
                while j < len(children):
                    next_node = children[j]
                    if next_node.type == "atx_heading":
                        break
                    body_parts.append(_get_text(next_node, source))
                    end_line = next_node.end_point[0] + 1
                    j += 1

                body = "\n".join(body_parts).strip()
                # Reuse FunctionInfo as a named "section" entity
                result.functions.append(FunctionInfo(
                    name=heading_text,
                    qualified_name=f"section:{heading_text}",
                    file_path=result.file_path,
                    start_line=start_line,
                    end_line=end_line,
                    signature=f"{'#' * level} {heading_text}",
                    docstring=None,
                    is_async=False,
                    is_method=False,
                    body=body,
                ))
                i = j  # Skip consumed content nodes
            else:
                i += 1
