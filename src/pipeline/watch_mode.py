"""File watcher for incremental re-indexing using watchdog."""
from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path
from typing import Optional

from watchdog.events import FileSystemEventHandler, FileSystemEvent
from watchdog.observers import Observer

logger = logging.getLogger(__name__)

DEBOUNCE_SECONDS = 2.0


class CodebaseEventHandler(FileSystemEventHandler):
    def __init__(self, callback, loop: asyncio.AbstractEventLoop):
        super().__init__()
        self._callback = callback
        self._loop = loop
        self._pending: dict[str, float] = {}
        self._debounce_task: Optional[asyncio.Task] = None

    def on_modified(self, event: FileSystemEvent):
        if not event.is_directory:
            self._queue(event.src_path)

    def on_created(self, event: FileSystemEvent):
        if not event.is_directory:
            self._queue(event.src_path)

    def _queue(self, path: str):
        self._pending[path] = time.time()
        if self._debounce_task is None or self._debounce_task.done():
            self._debounce_task = asyncio.run_coroutine_threadsafe(
                self._flush_pending(), self._loop
            )

    async def _flush_pending(self):
        await asyncio.sleep(DEBOUNCE_SECONDS)
        paths = list(self._pending.keys())
        self._pending.clear()
        if paths:
            logger.info("Re-indexing %d changed files", len(paths))
            await self._callback(paths)


async def watch_codebase(
    codebase_path: Path,
    codebase_id: str,
    force_reindex: bool = False,
):
    """Watch a codebase directory and re-index on changes."""
    loop = asyncio.get_event_loop()

    async def on_changes(changed_paths: list[str]):
        from src.pipeline.indexing_pipeline import run_indexing
        logger.info("Triggered re-index for: %s", changed_paths)
        await run_indexing(codebase_path, codebase_id, force_reindex=False)

    handler = CodebaseEventHandler(on_changes, loop)
    observer = Observer()
    observer.schedule(handler, str(codebase_path), recursive=True)
    observer.start()
    logger.info("Watching %s for changes...", codebase_path)

    try:
        while True:
            await asyncio.sleep(1)
    except (KeyboardInterrupt, asyncio.CancelledError):
        observer.stop()
        observer.join()
        logger.info("File watcher stopped")
