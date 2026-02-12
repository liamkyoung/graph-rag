from pathlib import Path
from typing import Optional

EXTENSION_MAP: dict[str, str] = {
    # Python
    ".py": "python",
    ".pyi": "python",
    # JavaScript / TypeScript
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    # Web
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".scss": "css",
    # JVM
    ".java": "java",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".scala": "scala",
    # C family
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    # C#
    ".cs": "csharp",
    ".csx": "csharp",
    # Go / Rust
    ".go": "go",
    ".rs": "rust",
    # Ruby / PHP
    ".rb": "ruby",
    ".php": "php",
    # Shell
    ".sh": "bash",
    ".bash": "bash",
    ".zsh": "bash",
    # Config / data
    ".yaml": "yaml",
    ".yml": "yaml",
    ".json": "json",
    ".toml": "toml",
    ".xml": "xml",
    # Markdown / docs
    ".md": "markdown",
    ".mdx": "markdown",
    ".rst": "rst",
    # SQL
    ".sql": "sql",
    # Swift / Dart
    ".swift": "swift",
    ".dart": "dart",
    # Lua / R / Julia
    ".lua": "lua",
    ".r": "r",
    ".R": "r",
    ".jl": "julia",
}

SHEBANG_MAP: dict[str, str] = {
    "python": "python",
    "python3": "python",
    "node": "javascript",
    "nodejs": "javascript",
    "ruby": "ruby",
    "ruby3": "ruby",
    "perl": "perl",
    "bash": "bash",
    "sh": "bash",
    "zsh": "bash",
    "php": "php",
}

BINARY_EXTENSIONS: set[str] = {
    ".pyc", ".pyo", ".pyd",
    ".so", ".dylib", ".dll", ".exe", ".obj", ".o", ".a",
    ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".ico", ".svg",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx",
    ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar",
    ".mp3", ".mp4", ".avi", ".mov", ".wav",
    ".ttf", ".otf", ".woff", ".woff2",
    ".db", ".sqlite", ".sqlite3",
    ".bin", ".dat", ".pkl", ".pickle",
    ".lock",
}


def detect_language(path: Path) -> Optional[str]:
    suffix = path.suffix.lower()
    if suffix in BINARY_EXTENSIONS:
        return None
    if suffix in EXTENSION_MAP:
        return EXTENSION_MAP[suffix]
    # Try shebang
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            first_line = f.readline().strip()
        if first_line.startswith("#!"):
            parts = first_line.lstrip("#!").strip().split()
            if parts:
                interpreter = Path(parts[0]).name
                if interpreter in SHEBANG_MAP:
                    return SHEBANG_MAP[interpreter]
                if len(parts) > 1:
                    interpreter2 = Path(parts[-1]).name
                    if interpreter2 in SHEBANG_MAP:
                        return SHEBANG_MAP[interpreter2]
    except (OSError, UnicodeDecodeError):
        pass
    return "text"


def is_binary(path: Path) -> bool:
    if path.suffix.lower() in BINARY_EXTENSIONS:
        return True
    try:
        with open(path, "rb") as f:
            chunk = f.read(8192)
        return b"\x00" in chunk
    except OSError:
        return True
