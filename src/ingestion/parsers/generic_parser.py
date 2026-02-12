"""Generic fallback parser: returns raw text as a single parse result."""
from pathlib import Path

from ..models import ParseResult
from .base_parser import BaseParser


class GenericParser(BaseParser):
    """Handles any language without structural extraction — raw text only."""

    def supported_languages(self) -> list[str]:
        return []  # Fallback for all languages

    def parse(self, path: Path) -> ParseResult:
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            return ParseResult(
                file_path=str(path), relative_path=path.name,
                language="text", line_count=0, parse_error=str(e),
            )

        lines = content.splitlines()
        return ParseResult(
            file_path=str(path),
            relative_path=path.name,
            language="text",
            line_count=len(lines),
            raw_content=content,
        )
