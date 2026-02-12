"""End-to-end indexing pipeline: file walk → parse → chunk → index."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
from pathlib import Path
from typing import Optional

from rich.console import Console

from config.settings import settings
from src.embeddings.embedder_factory import get_embedder
from src.graph.graph_builder import GraphBuilder
from src.ingestion.chunkers.ast_chunker import ASTChunker
from src.ingestion.file_walker import walk_codebase
from src.ingestion.models import ParseResult
from src.ingestion.parsers.parser_registry import get_parser
from src.storage.bm25_index import BM25Index
from src.storage.chroma_store import ChromaStore
from src.storage.index_manager import IndexManager
from .progress_tracker import indexing_progress

logger = logging.getLogger(__name__)
console = Console()

MANIFEST_DIR = Path("./data")
MAX_PARSE_CONCURRENCY = os.cpu_count() or 4


def _file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _load_manifest(codebase_id: str) -> dict[str, str]:
    manifest_path = MANIFEST_DIR / f"{codebase_id}_manifest.json"
    if manifest_path.exists():
        return json.loads(manifest_path.read_text())
    return {}


def _save_manifest(codebase_id: str, manifest: dict[str, str]):
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = MANIFEST_DIR / f"{codebase_id}_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2))


class IndexingPipeline:
    def __init__(
        self,
        codebase_id: str,
        codebase_path: Path,
        graph_builder: Optional[GraphBuilder] = None,
    ):
        self.codebase_id = codebase_id
        self.codebase_path = codebase_path
        self.embedder = get_embedder()
        self.chroma = ChromaStore()
        self.bm25 = BM25Index()
        self.bm25.load(codebase_id)
        self.index_manager = IndexManager(self.chroma, self.bm25, self.embedder)
        self.graph_builder = graph_builder
        self.chunker = ASTChunker(codebase_id=codebase_id)

    async def run(self, force_reindex: bool = False) -> dict:
        """Run full indexing pipeline. Returns summary statistics."""
        manifest = {} if force_reindex else _load_manifest(self.codebase_id)
        new_manifest: dict[str, str] = {}

        # Collect all files
        all_files = list(walk_codebase(self.codebase_path))
        console.print(f"[cyan]Found {len(all_files)} files to process[/cyan]")

        # Filter to changed files
        changed_files = []
        for path, lang in all_files:
            path_str = str(path)
            fhash = _file_hash(path)
            new_manifest[path_str] = fhash
            if manifest.get(path_str) != fhash:
                changed_files.append((path, lang))

        console.print(
            f"[yellow]{len(changed_files)} files changed / new (skipping {len(all_files) - len(changed_files)} unchanged)[/yellow]"
        )

        if not changed_files:
            console.print("[green]Nothing to index![/green]")
            return {"files_processed": 0, "chunks_indexed": 0}

        stats = {"files_processed": 0, "chunks_indexed": 0, "parse_errors": 0}
        sem = asyncio.Semaphore(MAX_PARSE_CONCURRENCY * 2)

        async def parse_file(path: Path, lang: str) -> Optional[ParseResult]:
            async with sem:
                parser = get_parser(lang)
                result = await asyncio.to_thread(parser.parse, path)
                result.relative_path = str(path.relative_to(self.codebase_path))
                return result

        with indexing_progress(len(changed_files), f"Indexing {self.codebase_id}") as (prog, task):
            # Process in batches of 50
            batch_size = 50
            for batch_start in range(0, len(changed_files), batch_size):
                batch = changed_files[batch_start:batch_start + batch_size]

                # Parse concurrently
                parse_tasks = [parse_file(p, l) for p, l in batch]
                parse_results = await asyncio.gather(*parse_tasks, return_exceptions=True)

                all_chunks = []
                graph_results = []
                for pr in parse_results:
                    if isinstance(pr, Exception):
                        logger.warning("Parse error: %s", pr)
                        stats["parse_errors"] += 1
                        continue
                    if pr is None or pr.parse_error:
                        stats["parse_errors"] += 1
                        continue
                    chunks = self.chunker.chunk(pr)
                    all_chunks.extend(chunks)
                    graph_results.append(pr)
                    stats["files_processed"] += 1

                if all_chunks:
                    await self.index_manager.index_chunks(all_chunks, self.codebase_id)
                    stats["chunks_indexed"] += len(all_chunks)

                if self.graph_builder and graph_results:
                    await self.graph_builder.build_from_parse_results(graph_results)

                prog.advance(task, len(batch))

        _save_manifest(self.codebase_id, new_manifest)
        console.print(
            f"[green]Done! Processed {stats['files_processed']} files, "
            f"indexed {stats['chunks_indexed']} chunks.[/green]"
        )
        return stats


async def run_indexing(
    codebase_path: str | Path,
    codebase_id: Optional[str] = None,
    force_reindex: bool = False,
    use_graph: bool = True,
) -> dict:
    path = Path(codebase_path).resolve()
    if not path.exists():
        raise ValueError(f"Codebase path does not exist: {path}")

    codebase_id = codebase_id or path.name

    graph_builder = None
    if use_graph:
        try:
            from src.graph.graph_builder import GraphBuilder
            graph_builder = GraphBuilder(codebase_id=codebase_id)
            await graph_builder.initialize()
        except Exception as e:
            logger.warning("Graph builder unavailable (Neo4j not connected?): %s", e)

    pipeline = IndexingPipeline(
        codebase_id=codebase_id,
        codebase_path=path,
        graph_builder=graph_builder,
    )
    return await pipeline.run(force_reindex=force_reindex)


if __name__ == "__main__":
    import sys
    import argparse

    parser = argparse.ArgumentParser(description="Index a codebase")
    parser.add_argument("path", help="Path to codebase directory")
    parser.add_argument("--id", help="Codebase ID (default: directory name)")
    parser.add_argument("--force", action="store_true", help="Force full reindex")
    parser.add_argument("--no-graph", action="store_true", help="Skip Neo4j graph building")
    args = parser.parse_args()

    result = asyncio.run(run_indexing(args.path, args.id, args.force, not args.no_graph))
    print(json.dumps(result, indent=2))
