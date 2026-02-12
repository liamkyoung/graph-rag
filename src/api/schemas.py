"""Pydantic request/response models for FastAPI."""
from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field


class IndexRequest(BaseModel):
    codebase_path: str = Field(..., description="Absolute or relative path to the codebase directory")
    codebase_id: Optional[str] = Field(None, description="Unique ID for this codebase (default: directory name)")
    force_reindex: bool = Field(False, description="Force full reindex even for unchanged files")
    use_graph: bool = Field(True, description="Build Neo4j knowledge graph")


class IndexResponse(BaseModel):
    codebase_id: str
    status: str  # "started" | "completed" | "error"
    message: Optional[str] = None


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    codebase_id: Optional[str] = None
    stream: bool = Field(True, description="Stream tokens via SSE")


class QueryResponse(BaseModel):
    answer: str
    sources: list[str] = []
    query_type: str = "HYBRID"


class StatusResponse(BaseModel):
    codebase_id: str
    chunks_indexed: int
    files_indexed: int
    status: str


class HealthResponse(BaseModel):
    status: str  # "healthy" | "degraded" | "unhealthy"
    services: dict[str, Any]


class DependencyGraphResponse(BaseModel):
    nodes: list[dict]
    edges: list[dict]
