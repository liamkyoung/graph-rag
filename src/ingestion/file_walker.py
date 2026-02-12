"""Walk a codebase directory, respecting .gitignore and skip lists."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterator, Optional

import pathspec

from .language_detector import detect_language, is_binary

logger = logging.getLogger(__name__)

SKIP_DIRS: set[str] = {
    "node_modules", "__pycache__", ".git", ".svn", ".hg",
    ".tox", ".venv", "venv", "env", ".env",
    "dist", "build", "target", "out", ".next", ".nuxt",
    ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "coverage", ".coverage", "htmlcov",
    ".idea", ".vscode", ".eclipse",
    "vendor", "Pods", ".gradle",
}

MAX_FILE_SIZE_BYTES: int = 2 * 1024 * 1024  # 2 MB


def _load_gitignore(root: Path) -> Optional[pathspec.PathSpec]:
    gitignore_path = root / ".gitignore"
    if not gitignore_path.exists():
        return None
    try:
        with open(gitignore_path, "r", encoding="utf-8") as f:
            patterns = f.read()
        return pathspec.PathSpec.from_lines("gitwildmatch", patterns.splitlines())
    except OSError:
        return None


def walk_codebase(
    root: Path,
    extensions: Optional[set[str]] = None,
    skip_dirs: Optional[set[str]] = None,
) -> Iterator[tuple[Path, str]]:
    """Yield (file_path, language) for every non-binary source file under root.

    Args:
        root: Root directory to walk.
        extensions: Whitelist of file extensions (e.g. {'.py', '.ts'}).
                    If None, all detected languages are included.
        skip_dirs: Additional directory names to skip.
    """
    root = root.resolve()
    combined_skip = SKIP_DIRS | (skip_dirs or set())
    gitignore = _load_gitignore(root)

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue

        # Skip blacklisted directories
        relative = path.relative_to(root)
        parts = relative.parts
        if any(p in combined_skip for p in parts[:-1]):
            continue

        # Respect .gitignore
        if gitignore and gitignore.match_file(str(relative)):
            continue

        # Skip oversized files
        try:
            if path.stat().st_size > MAX_FILE_SIZE_BYTES:
                logger.debug("Skipping oversized file: %s", path)
                continue
        except OSError:
            continue

        # Skip binaries
        if is_binary(path):
            continue

        # Extension whitelist
        if extensions and path.suffix.lower() not in extensions:
            continue

        language = detect_language(path)
        if language is None:
            continue

        yield path, language


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python -m src.ingestion.file_walker <path>")
        sys.exit(1)

    target = Path(sys.argv[1])
    count = 0
    for fp, lang in walk_codebase(target):
        print(f"{lang:20s} {fp}")
        count += 1
    print(f"\nTotal files: {count}")
