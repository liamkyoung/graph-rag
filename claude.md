# Graph RAG Codebase Analyzer

**Goal**: 100% local, private Graph RAG system that analyzes any codebase using local LLMs (Ollama). No data leaves your machine.

## Finalized Technology Stack

| Component | Technology |
|---|---|
| **LLM** | `qwen2.5-coder:14b` via Ollama |
| **Embeddings** | `nomic-embed-text` via Ollama |
| **Vector DB** | ChromaDB 0.6.x (embedded, persistent) |
| **Graph DB** | Neo4j 5.26 Community (Docker) |
| **Code Parser** | Tree-sitter (`tree-sitter-languages`) |
| **RAG Framework** | LlamaIndex (retrieval) + LangGraph (agent routing) |
| **Keyword Search** | `rank-bm25` |
| **Reranker** | `cross-encoder/ms-marco-MiniLM-L-6-v2` (optional) |
| **API** | FastAPI + uvicorn |
| **Chat UI** | Chainlit 2.3.x |
| **Config** | Pydantic Settings |

## Key Architectural Decision

**LazyGraphRAG pattern**: Knowledge graph built from deterministic AST analysis (Tree-sitter), NOT LLM-based entity extraction. LLMs invoked only at query time. ~50x cheaper/faster than Microsoft GraphRAG.

## Quick Start

```bash
# 1. Start Neo4j
docker compose up neo4j -d

# 2. Pull Ollama models
./scripts/pull_ollama_models.sh

# 3. Install Python deps
pip install -r requirements.txt

# 4. Copy env config
cp .env.example .env

# 5. Index a codebase
python -m src.pipeline.indexing_pipeline /path/to/your/repo

# 6. Start API + UI
python -m src.api.fastapi_app   # API on :8000
chainlit run src/api/chainlit_app.py  # Chat UI on :8001

# Or with Docker
docker compose up
```

## Query Flow

```
Question → LangGraph planner → STRUCTURAL/SEMANTIC/HYBRID
         → Parallel: ChromaDB (cosine) + BM25 + Neo4j Cypher
         → RRF fusion (graph weighted 1.5x for structural)
         → Optional cross-encoder reranker
         → Context builder (sorted by file/line, code fences)
         → Ollama qwen2.5-coder:14b → streaming answer
```

## API Endpoints

| Method | Path | Description |
|---|---|---|
| POST | `/index` | Start indexing a codebase (background task) |
| GET | `/status/{task_id}` | Check indexing progress |
| POST | `/query` | Ask a question (SSE streaming) |
| GET | `/health` | Service health check |
| GET | `/graph/dependencies/{id}` | Module dependency graph |
| GET | `/graph/functions/{name}/callers` | Function callers |
| GET | `/graph/functions/{name}/callees` | Function callees |

## Environment Variables

See `.env.example` for all configuration options. Key vars:
- `OLLAMA_BASE_URL` — Ollama API (default: `http://localhost:11434`)
- `NEO4J_URI/USER/PASSWORD` — Graph database
- `CHROMA_PERSIST_DIR` — Vector store path
- `ENABLE_RERANKER=true` — Enable cross-encoder reranking
- `EMBED_PROVIDER=graphcodebert` — Optional HF embeddings upgrade

## Testing

```bash
pytest tests/unit/           # Fast, no external services
pytest tests/integration/    # No Ollama/Neo4j needed
pytest tests/                # Full suite
```
