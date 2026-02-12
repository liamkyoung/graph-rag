"""Sliding window chunker for unsupported languages or oversized code blocks."""
from __future__ import annotations

AVG_CHARS_PER_TOKEN: float = 3.5


class SlidingWindowChunker:
    """Split raw text into overlapping windows.

    Returns list of (text, start_line_1indexed, end_line_1indexed).
    """

    def __init__(self, max_tokens: int = 512, overlap_tokens: int = 50):
        self.max_chars = int(max_tokens * AVG_CHARS_PER_TOKEN)
        self.overlap_chars = int(overlap_tokens * AVG_CHARS_PER_TOKEN)

    def chunk_text(self, text: str) -> list[tuple[str, int, int]]:
        if not text.strip():
            return []

        lines = text.splitlines()
        results: list[tuple[str, int, int]] = []

        start_idx = 0
        while start_idx < len(lines):
            # Accumulate lines up to max_chars
            chunk_lines = []
            char_count = 0
            end_idx = start_idx

            while end_idx < len(lines):
                line_len = len(lines[end_idx]) + 1  # +1 for newline
                if char_count + line_len > self.max_chars and chunk_lines:
                    break
                chunk_lines.append(lines[end_idx])
                char_count += line_len
                end_idx += 1

            if not chunk_lines:
                # Single line exceeds max_chars — include it anyway
                chunk_lines = [lines[start_idx]]
                end_idx = start_idx + 1

            chunk_text = "\n".join(chunk_lines)
            results.append((chunk_text, start_idx + 1, end_idx))

            if end_idx >= len(lines):
                break

            # Advance with overlap: step back by overlap_chars worth of lines
            overlap_chars = 0
            new_start = end_idx
            for i in range(end_idx - 1, start_idx - 1, -1):
                overlap_chars += len(lines[i]) + 1
                if overlap_chars >= self.overlap_chars:
                    new_start = i
                    break

            start_idx = new_start if new_start > start_idx else end_idx

        return results
