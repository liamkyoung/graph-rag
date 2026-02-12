"""AST-aware chunker: splits code at function/class boundaries."""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Optional

from ..models import ClassInfo, CodeChunk, FunctionInfo, ParseResult
from .sliding_window import SlidingWindowChunker

logger = logging.getLogger(__name__)

MAX_CHUNK_TOKENS: int = 512
AVG_CHARS_PER_TOKEN: float = 3.5  # conservative estimate


def _token_estimate(text: str) -> int:
    return max(1, int(len(text) / AVG_CHARS_PER_TOKEN))


def _make_chunk_id(file_path: str, start_line: int, chunk_type: str, name: str = "") -> str:
    raw = f"{file_path}:{start_line}:{chunk_type}:{name}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _build_context_prefix(
    file_path: str,
    class_name: Optional[str] = None,
    func_name: Optional[str] = None,
    language: str = "",
) -> str:
    parts = [f"[File: {file_path}]"]
    if class_name:
        parts.append(f"[Class: {class_name}]")
    if func_name:
        parts.append(f"[Function: {func_name}]")
    return " ".join(parts) + "\n"


class ASTChunker:
    """Produces CodeChunk objects from a ParseResult.

    Strategy:
    - Each top-level function → one chunk (with context prefix)
    - Each class method → one chunk (class context prepended)
    - Each class body (without methods) → one chunk if it has docstring/fields
    - Files with no AST entities → sliding window fallback
    - Chunks > MAX_CHUNK_TOKENS → split with sliding window
    """

    def __init__(self, codebase_id: str = ""):
        self.codebase_id = codebase_id
        self._slider = SlidingWindowChunker(
            max_tokens=MAX_CHUNK_TOKENS,
            overlap_tokens=50,
        )

    def chunk(self, parse_result: ParseResult) -> list[CodeChunk]:
        chunks: list[CodeChunk] = []
        has_ast = bool(parse_result.functions or parse_result.classes)

        rel_path = parse_result.relative_path

        if not has_ast:
            # Fallback: sliding window on raw text
            return self._sliding_window_fallback(parse_result)

        seen_lines: set[int] = set()

        # Top-level functions
        for fn in parse_result.functions:
            if fn.is_method:
                continue
            chunk = self._function_chunk(fn, rel_path, parse_result.language, None)
            chunks.append(chunk)
            seen_lines.update(range(fn.start_line, fn.end_line + 1))

        # Classes
        for cls in parse_result.classes:
            cls_chunks = self._class_chunks(cls, rel_path, parse_result.language)
            chunks.extend(cls_chunks)
            seen_lines.update(range(cls.start_line, cls.end_line + 1))

        # Residual lines (imports, module-level code)
        if parse_result.raw_content:
            lines = parse_result.raw_content.splitlines()
            residual_lines = [
                (i + 1, line) for i, line in enumerate(lines)
                if (i + 1) not in seen_lines and line.strip()
            ]
            if residual_lines:
                residual_text = "\n".join(line for _, line in residual_lines)
                if _token_estimate(residual_text) > 20:
                    prefix = _build_context_prefix(rel_path, language=parse_result.language)
                    chunk_id = _make_chunk_id(rel_path, 1, "module")
                    chunks.append(CodeChunk(
                        chunk_id=chunk_id,
                        content=prefix + residual_text,
                        file_path=parse_result.file_path,
                        start_line=1,
                        end_line=len(lines),
                        chunk_type="module",
                        language=parse_result.language,
                        codebase_id=self.codebase_id,
                    ))

        return chunks

    def _function_chunk(
        self,
        fn: FunctionInfo,
        rel_path: str,
        language: str,
        parent_class: Optional[str],
    ) -> CodeChunk:
        prefix = _build_context_prefix(rel_path, class_name=parent_class, func_name=fn.name)
        # Context: include docstring header if present
        header = ""
        if fn.docstring:
            header = f'"""{fn.docstring}"""\n'
        content = prefix + header + fn.body

        # Split if too long
        if _token_estimate(content) > MAX_CHUNK_TOKENS:
            # Include signature + docstring + first N chars
            sig_part = prefix + header + fn.signature + "\n"
            remaining = content[len(sig_part):]
            content = sig_part + remaining[:int(MAX_CHUNK_TOKENS * AVG_CHARS_PER_TOKEN)]

        chunk_id = _make_chunk_id(fn.file_path, fn.start_line, "function", fn.name)
        return CodeChunk(
            chunk_id=chunk_id,
            content=content,
            file_path=fn.file_path,
            start_line=fn.start_line,
            end_line=fn.end_line,
            chunk_type="function",
            language=language,
            entity_name=fn.qualified_name,
            parent_class=parent_class,
            decorators=fn.decorators,
            codebase_id=self.codebase_id,
        )

    def _class_chunks(
        self, cls: ClassInfo, rel_path: str, language: str
    ) -> list[CodeChunk]:
        chunks: list[CodeChunk] = []

        # Class header chunk (docstring + class signature)
        header_lines = [f"class {cls.name}({', '.join(cls.bases)}):" if cls.bases else f"class {cls.name}:"]
        if cls.decorators:
            header_lines = [f"@{d}" for d in cls.decorators] + header_lines
        if cls.docstring:
            header_lines.append(f'    """{cls.docstring}"""')
        header_text = "\n".join(header_lines)
        prefix = _build_context_prefix(rel_path, class_name=cls.name)
        chunk_id = _make_chunk_id(cls.file_path, cls.start_line, "class", cls.name)
        chunks.append(CodeChunk(
            chunk_id=chunk_id,
            content=prefix + header_text,
            file_path=cls.file_path,
            start_line=cls.start_line,
            end_line=cls.end_line,
            chunk_type="class",
            language=language,
            entity_name=cls.qualified_name,
            codebase_id=self.codebase_id,
        ))

        # Method chunks
        for method in cls.methods:
            chunk = self._function_chunk(method, rel_path, language, cls.name)
            chunks.append(chunk)

        return chunks

    def _sliding_window_fallback(self, parse_result: ParseResult) -> list[CodeChunk]:
        if not parse_result.raw_content:
            return []
        windows = self._slider.chunk_text(parse_result.raw_content)
        chunks = []
        for i, (text, start_line, end_line) in enumerate(windows):
            prefix = _build_context_prefix(parse_result.relative_path, language=parse_result.language)
            chunk_id = _make_chunk_id(parse_result.file_path, start_line, "text", str(i))
            chunks.append(CodeChunk(
                chunk_id=chunk_id,
                content=prefix + text,
                file_path=parse_result.file_path,
                start_line=start_line,
                end_line=end_line,
                chunk_type="text",
                language=parse_result.language,
                codebase_id=self.codebase_id,
            ))
        return chunks
