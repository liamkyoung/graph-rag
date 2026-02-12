"""FastAPI application: indexing, querying, and health endpoints."""
from __future__ import annotations

import asyncio
import json
import logging
import logging.config
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator, Optional

import yaml
from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from config.settings import settings
from .schemas import (
    DependencyGraphResponse,
    HealthResponse,
    IndexRequest,
    IndexResponse,
    QueryRequest,
    QueryResponse,
    StatusResponse,
)

logger = logging.getLogger(__name__)

# Global pipeline instance (lazy init)
_query_pipelines: dict[str, object] = {}
_indexing_tasks: dict[str, dict] = {}


def _setup_logging():
    log_config_path = Path("config/logging.yaml")
    if log_config_path.exists():
        with open(log_config_path) as f:
            cfg = yaml.safe_load(f)
        # Ensure log directory exists
        Path("./data").mkdir(parents=True, exist_ok=True)
        logging.config.dictConfig(cfg)
    else:
        logging.basicConfig(level=getattr(logging, settings.log_level.upper()))


@asynccontextmanager
async def lifespan(app: FastAPI):
    _setup_logging()
    logger.info("Graph RAG API starting up")
    yield
    logger.info("Graph RAG API shutting down")


app = FastAPI(
    title="Graph RAG Codebase Analyzer",
    description="100% local Graph RAG for codebase analysis",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


async def _run_indexing(request: IndexRequest, task_id: str):
    """Background indexing task."""
    try:
        _indexing_tasks[task_id] = {"status": "running", "codebase_id": request.codebase_id}
        from src.pipeline.indexing_pipeline import run_indexing

        result = await run_indexing(
            codebase_path=request.codebase_path,
            codebase_id=request.codebase_id,
            force_reindex=request.force_reindex,
            use_graph=request.use_graph,
        )
        _indexing_tasks[task_id] = {
            "status": "completed",
            "codebase_id": request.codebase_id or Path(request.codebase_path).name,
            **result,
        }
        logger.info("Indexing completed for %s: %s", request.codebase_id, result)
    except Exception as e:
        logger.error("Indexing failed: %s", e, exc_info=True)
        _indexing_tasks[task_id] = {
            "status": "error",
            "error": str(e),
            "codebase_id": request.codebase_id,
        }


@app.post("/index", response_model=IndexResponse)
async def index_codebase(request: IndexRequest, background_tasks: BackgroundTasks):
    """Start indexing a codebase. Returns immediately; poll /status for progress."""
    import uuid
    task_id = str(uuid.uuid4())
    codebase_id = request.codebase_id or Path(request.codebase_path).name
    request = IndexRequest(**{**request.model_dump(), "codebase_id": codebase_id})
    background_tasks.add_task(_run_indexing, request, task_id)
    _indexing_tasks[task_id] = {"status": "started", "codebase_id": codebase_id}
    return IndexResponse(codebase_id=codebase_id, status="started", message=f"Task ID: {task_id}")


@app.get("/status/{task_id}")
async def get_indexing_status(task_id: str):
    """Get status of an indexing task."""
    if task_id not in _indexing_tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    return _indexing_tasks[task_id]


@app.post("/query")
async def query_codebase(request: QueryRequest):
    """Query the indexed codebase. Streams SSE tokens if stream=true."""
    from src.pipeline.query_pipeline import QueryPipeline

    pipeline = QueryPipeline(codebase_id=request.codebase_id)

    if request.stream:
        async def event_generator() -> AsyncIterator[bytes]:
            try:
                async for token in pipeline.stream(request.question, request.codebase_id):
                    data = json.dumps({"token": token})
                    yield f"data: {data}\n\n".encode()
                yield b"data: [DONE]\n\n"
            except Exception as e:
                yield f"data: {json.dumps({'error': str(e)})}\n\n".encode()

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )
    else:
        state = await pipeline.run(request.question, request.codebase_id)
        return QueryResponse(
            answer=state["answer"],
            sources=state["sources"],
            query_type=state["query_type"],
        )


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Check health of all services."""
    services: dict = {}

    # Ollama
    try:
        from src.llm.ollama_client import OllamaClient
        client = OllamaClient()
        ok = await client.health_check()
        services["ollama"] = {"status": "healthy" if ok else "unhealthy", "model": settings.ollama_llm_model}
    except Exception as e:
        services["ollama"] = {"status": "unhealthy", "error": str(e)}

    # ChromaDB
    try:
        from src.storage.chroma_store import ChromaStore
        store = ChromaStore()
        count = store.count()
        services["chromadb"] = {"status": "healthy", "chunks": count}
    except Exception as e:
        services["chromadb"] = {"status": "unhealthy", "error": str(e)}

    # Neo4j
    try:
        from src.graph.neo4j_client import Neo4jClient
        neo = Neo4jClient()
        await neo.verify_connectivity()
        services["neo4j"] = {"status": "healthy"}
        await neo.close()
    except Exception as e:
        services["neo4j"] = {"status": "unavailable", "error": str(e)}

    all_critical = all(
        services.get(s, {}).get("status") in ("healthy", "unavailable")
        for s in ("ollama", "chromadb")
    )
    overall = "healthy" if all_critical else "degraded"
    return HealthResponse(status=overall, services=services)


@app.get("/graph/dependencies/{codebase_id}", response_model=DependencyGraphResponse)
async def get_dependency_graph(codebase_id: str):
    """Return module dependency graph as nodes+edges for visualization."""
    try:
        from src.graph.neo4j_client import Neo4jClient
        from src.graph.queries.dependency_queries import get_module_dependency_graph

        neo = Neo4jClient()
        await neo.verify_connectivity()
        graph = await get_module_dependency_graph(neo, codebase_id)
        await neo.close()
        return DependencyGraphResponse(**graph)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph unavailable: {e}")


@app.get("/graph/functions/{name}/callers")
async def get_function_callers(name: str, codebase_id: Optional[str] = None):
    """Get all functions that call the named function."""
    try:
        from src.graph.neo4j_client import Neo4jClient
        from src.graph.queries.dependency_queries import get_callers

        neo = Neo4jClient()
        await neo.verify_connectivity()
        result = await get_callers(neo, name, codebase_id)
        await neo.close()
        return result
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph unavailable: {e}")


@app.get("/graph/functions/{name}/callees")
async def get_function_callees(name: str, codebase_id: Optional[str] = None):
    """Get all functions called by the named function."""
    try:
        from src.graph.neo4j_client import Neo4jClient
        from src.graph.queries.dependency_queries import get_callees

        neo = Neo4jClient()
        await neo.verify_connectivity()
        result = await get_callees(neo, name, codebase_id)
        await neo.close()
        return result
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Graph unavailable: {e}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.api.fastapi_app:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=False,
        log_level=settings.log_level.lower(),
    )
