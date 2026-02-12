"""LangGraph query pipeline: plan → retrieve → merge → rerank → context → generate."""
from __future__ import annotations

import asyncio
import logging
from typing import AsyncIterator, Optional

from src.agents.query_planner import plan_query_node
from src.agents.state import QueryState
from src.agents.synthesis_agent import stream_synthesis
from src.embeddings.embedder_factory import get_embedder
from src.llm.ollama_client import OllamaClient
from src.retrieval.bm25_retriever import BM25Retriever
from src.retrieval.context_builder import build_context
from src.retrieval.graph_retriever import GraphRetriever
from src.retrieval.hybrid_retriever import HybridRetriever, _rrf_score
from src.retrieval.reranker import rerank
from src.retrieval.vector_retriever import VectorRetriever
from src.storage.bm25_index import BM25Index
from src.storage.chroma_store import ChromaStore

logger = logging.getLogger(__name__)


class QueryPipeline:
    def __init__(
        self,
        codebase_id: Optional[str] = None,
        neo4j_client=None,
    ):
        self.codebase_id = codebase_id
        embedder = get_embedder()
        chroma = ChromaStore()
        bm25 = BM25Index()
        if codebase_id:
            bm25.load(codebase_id)

        graph_retriever = GraphRetriever(neo4j_client) if neo4j_client else None

        self.hybrid = HybridRetriever(
            vector_retriever=VectorRetriever(chroma, embedder),
            bm25_retriever=BM25Retriever(bm25),
            graph_retriever=graph_retriever,
        )
        self.llm = OllamaClient()

    async def run(self, question: str, codebase_id: Optional[str] = None) -> QueryState:
        """Run full pipeline and return final state."""
        cid = codebase_id or self.codebase_id

        # 1. Plan
        state: QueryState = {
            "question": question,
            "codebase_id": cid,
            "query_type": "HYBRID",
            "needs_graph": False,
            "keywords": [],
            "vector_results": [],
            "bm25_results": [],
            "graph_results": [],
            "merged_results": [],
            "context": "",
            "answer": "",
            "sources": [],
        }
        state = plan_query_node(state)

        # 2. Retrieve (hybrid already does concurrent v+b+g)
        results = await self.hybrid.retrieve(
            question,
            n_results=15,
            codebase_id=cid,
        )
        state["merged_results"] = results

        # 3. Rerank
        results = await rerank(question, results, top_k=8)

        # 4. Build context
        context = build_context(results)
        state["context"] = context

        # 5. Synthesize
        from src.agents.synthesis_agent import make_synthesis_node
        synth = make_synthesis_node(self.llm)
        state = await synth(state)

        return state

    async def stream(
        self,
        question: str,
        codebase_id: Optional[str] = None,
    ) -> AsyncIterator[str]:
        """Stream answer tokens."""
        cid = codebase_id or self.codebase_id

        # Plan + retrieve synchronously first
        state: QueryState = {
            "question": question,
            "codebase_id": cid,
            "query_type": "HYBRID",
            "needs_graph": False,
            "keywords": [],
            "vector_results": [],
            "bm25_results": [],
            "graph_results": [],
            "merged_results": [],
            "context": "",
            "answer": "",
            "sources": [],
        }
        state = plan_query_node(state)
        results = await self.hybrid.retrieve(question, n_results=15, codebase_id=cid)
        results = await rerank(question, results, top_k=8)
        state["merged_results"] = results
        state["context"] = build_context(results)

        # Stream synthesis
        async for token in stream_synthesis(state, self.llm):
            yield token

    def get_sources(self, state: QueryState) -> list[str]:
        return state.get("sources", [])
