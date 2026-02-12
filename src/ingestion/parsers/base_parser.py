from abc import ABC, abstractmethod
from pathlib import Path

from ..models import ParseResult


class BaseParser(ABC):
    """Abstract base class for language-specific parsers."""

    @abstractmethod
    def parse(self, path: Path) -> ParseResult:
        """Parse a source file and return structured information."""
        ...

    def supported_languages(self) -> list[str]:
        """Return list of language identifiers this parser handles."""
        return []
