"""ChromaDB persistent vector store."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

import chromadb
from chromadb.config import Settings as ChromaSettings

from config.settings import settings
from src.ingestion.models import CodeChunk

logger = logging.getLogger(__name__)

COLLECTIONS = {
    "code_chunks": "Primary AST-chunked code units",
    "file_summaries": "Per-file summaries (first 100 lines + signatures)",
    "docstrings": "Function/class docstrings",
}


class ChromaStore:
    def __init__(self, persist_dir: Optional[str] = None):
        self.persist_dir = persist_dir or settings.chroma_persist_dir
        Path(self.persist_dir).mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=self.persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collections: dict[str, Any] = {}

    def _get_collection(self, name: str):
        if name not in self._collections:
            self._collections[name] = self._client.get_or_create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collections[name]

    def add_chunks(self, chunks: list[CodeChunk], embeddings: list[list[float]]):
        if not chunks:
            return
        collection = self._get_collection("code_chunks")
        ids = [c.chunk_id for c in chunks]
        documents = [c.content for c in chunks]
        metadatas = [
            {
                "chunk_id": c.chunk_id,
                "file_path": c.file_path,
                "language": c.language,
                "chunk_type": c.chunk_type,
                "entity_name": c.entity_name or "",
                "start_line": c.start_line,
                "end_line": c.end_line,
                "parent_class": c.parent_class or "",
                "decorators": ",".join(c.decorators),
                "codebase_id": c.codebase_id,
            }
            for c in chunks
        ]
        collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        logger.debug("Upserted %d chunks into code_chunks", len(chunks))

    def add_file_summary(
        self,
        file_path: str,
        summary_text: str,
        embedding: list[float],
        language: str,
        codebase_id: str,
    ):
        collection = self._get_collection("file_summaries")
        doc_id = f"file:{file_path}"
        collection.upsert(
            ids=[doc_id],
            documents=[summary_text],
            embeddings=[embedding],
            metadatas=[{"file_path": file_path, "language": language, "codebase_id": codebase_id}],
        )

    def add_docstring(
        self,
        entity_name: str,
        file_path: str,
        docstring: str,
        embedding: list[float],
        codebase_id: str,
    ):
        collection = self._get_collection("docstrings")
        doc_id = f"doc:{file_path}:{entity_name}"
        collection.upsert(
            ids=[doc_id],
            documents=[docstring],
            embeddings=[embedding],
            metadatas=[{"entity_name": entity_name, "file_path": file_path, "codebase_id": codebase_id}],
        )

    def query_chunks(
        self,
        embedding: list[float],
        n_results: int = 20,
        codebase_id: Optional[str] = None,
        where: Optional[dict] = None,
    ) -> list[dict]:
        collection = self._get_collection("code_chunks")
        where_filter = {}
        if codebase_id:
            where_filter["codebase_id"] = codebase_id
        if where:
            where_filter.update(where)

        kwargs: dict = {
            "query_embeddings": [embedding],
            "n_results": min(n_results, collection.count() or 1),
            "include": ["documents", "metadatas", "distances"],
        }
        if where_filter:
            kwargs["where"] = where_filter

        results = collection.query(**kwargs)
        output = []
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            output.append({"content": doc, "metadata": meta, "score": 1 - dist})
        return output

    def delete_codebase(self, codebase_id: str):
        for name in COLLECTIONS:
            try:
                coll = self._get_collection(name)
                coll.delete(where={"codebase_id": codebase_id})
            except Exception as e:
                logger.warning("Error deleting codebase %s from %s: %s", codebase_id, name, e)

    def count(self, collection_name: str = "code_chunks") -> int:
        return self._get_collection(collection_name).count()
