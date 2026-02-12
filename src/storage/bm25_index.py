"""BM25 keyword index with camelCase/snake_case tokenizer."""
from __future__ import annotations

import logging
import pickle
import re
from pathlib import Path
from typing import Optional

from rank_bm25 import BM25Okapi

from config.settings import settings
from src.ingestion.models import CodeChunk

logger = logging.getLogger(__name__)

INDEX_DIR = Path("./data/bm25_index")


def _tokenize(text: str) -> list[str]:
    """Split on whitespace and punctuation, handling camelCase and snake_case."""
    # Split camelCase: myFunctionName -> my Function Name
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    # Split on non-alphanumeric
    tokens = re.findall(r"[a-zA-Z0-9]+", text.lower())
    # Filter very short tokens
    return [t for t in tokens if len(t) > 1]


class BM25Index:
    def __init__(self, index_dir: Optional[Path] = None):
        self.index_dir = index_dir or INDEX_DIR
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self._index: Optional[BM25Okapi] = None
        self._docs: list[dict] = []  # [{chunk_id, content, metadata}]

    def _index_path(self, codebase_id: str) -> Path:
        return self.index_dir / f"{codebase_id}.pkl"

    def build(self, chunks: list[CodeChunk], codebase_id: str):
        """Build BM25 index from a list of chunks."""
        self._docs = [
            {
                "chunk_id": c.chunk_id,
                "content": c.content,
                "metadata": {
                    "file_path": c.file_path,
                    "chunk_type": c.chunk_type,
                    "entity_name": c.entity_name or "",
                    "start_line": c.start_line,
                    "end_line": c.end_line,
                    "codebase_id": c.codebase_id,
                    "language": c.language,
                },
            }
            for c in chunks
        ]
        corpus = [_tokenize(d["content"]) for d in self._docs]
        self._index = BM25Okapi(corpus)
        self._save(codebase_id)
        logger.info("BM25 index built: %d documents", len(self._docs))

    def add_chunks(self, chunks: list[CodeChunk], codebase_id: str):
        """Add chunks to an existing index (rebuild from scratch)."""
        existing = self._docs[:]
        new_ids = {c.chunk_id for c in chunks}
        # Replace existing docs with same chunk_id
        filtered = [d for d in existing if d["chunk_id"] not in new_ids]
        new_docs = [
            {
                "chunk_id": c.chunk_id,
                "content": c.content,
                "metadata": {
                    "file_path": c.file_path,
                    "chunk_type": c.chunk_type,
                    "entity_name": c.entity_name or "",
                    "start_line": c.start_line,
                    "end_line": c.end_line,
                    "codebase_id": c.codebase_id,
                    "language": c.language,
                },
            }
            for c in chunks
        ]
        self._docs = filtered + new_docs
        corpus = [_tokenize(d["content"]) for d in self._docs]
        self._index = BM25Okapi(corpus)
        self._save(codebase_id)

    def _save(self, codebase_id: str):
        path = self._index_path(codebase_id)
        with open(path, "wb") as f:
            pickle.dump({"index": self._index, "docs": self._docs}, f)
        logger.debug("BM25 index saved to %s", path)

    def load(self, codebase_id: str) -> bool:
        path = self._index_path(codebase_id)
        if not path.exists():
            return False
        with open(path, "rb") as f:
            data = pickle.load(f)
        self._index = data["index"]
        self._docs = data["docs"]
        logger.debug("BM25 index loaded: %d documents", len(self._docs))
        return True

    def search(self, query: str, n_results: int = 20) -> list[dict]:
        if self._index is None or not self._docs:
            return []
        tokens = _tokenize(query)
        if not tokens:
            return []
        scores = self._index.get_scores(tokens)
        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)
        results = []
        for idx, score in ranked[:n_results]:
            if score > 0:
                doc = self._docs[idx]
                results.append({
                    "content": doc["content"],
                    "metadata": doc["metadata"],
                    "score": float(score),
                    "chunk_id": doc["chunk_id"],
                })
        return results
