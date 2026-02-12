"""Build LLM context from retrieved results."""
from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)

MAX_CONTEXT_CHARS: int = 12000  # ~3000 tokens


def build_context(results: list[dict], max_chars: int = MAX_CONTEXT_CHARS) -> str:
    """Deduplicate, sort by file/line, and format results as markdown code blocks."""
    if not results:
        return ""

    # Deduplicate by chunk_id
    seen_ids: set[str] = set()
    unique_results = []
    for r in results:
        meta = r.get("metadata", {})
        cid = meta.get("chunk_id") or r.get("chunk_id") or r["content"][:50]
        if cid not in seen_ids:
            seen_ids.add(cid)
            unique_results.append(r)

    # Sort by file_path then start_line
    def sort_key(r):
        meta = r.get("metadata", {})
        return (meta.get("file_path", ""), meta.get("start_line", 0))

    unique_results.sort(key=sort_key)

    # Build context string
    sections = []
    current_file = None
    total_chars = 0

    for r in unique_results:
        meta = r.get("metadata", {})
        file_path = meta.get("file_path", "unknown")
        start_line = meta.get("start_line", 0)
        end_line = meta.get("end_line", 0)
        language = meta.get("language", "")
        content = r.get("content", "")

        # File header when file changes
        if file_path != current_file:
            header = f"\n### {file_path}\n"
            sections.append(header)
            current_file = file_path
            total_chars += len(header)

        if start_line and end_line:
            line_ref = f"Lines {start_line}–{end_line}"
        elif start_line:
            line_ref = f"Line {start_line}"
        else:
            line_ref = ""

        code_block = f"```{language}\n{content}\n```\n"
        if line_ref:
            code_block = f"*{line_ref}*\n" + code_block

        if total_chars + len(code_block) > max_chars:
            sections.append("\n*[Context truncated for length]*\n")
            break

        sections.append(code_block)
        total_chars += len(code_block)

    return "".join(sections)
