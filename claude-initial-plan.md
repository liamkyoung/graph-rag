Plan to implement │
│ │
│ Graph RAG Codebase Analyzer — Detailed Implementation Plan │
│ │
│ Context │
│ │
│ The existing claude.md outlines a high-level vision for a 100% local, private Graph RAG system to analyze any codebase using Ollama. This plan expands │
│ that vision with specific technology choices, rationale, data schemas, directory structure, and a phased implementation roadmap grounded in current │
│ (2025-2026) best practices. │
│ │
│ Problem it solves: Developers need to understand large, unfamiliar codebases quickly — tracing auth flows, finding API endpoints, mapping dependencies │
│ — without sending proprietary code to external APIs. │
│ │
│ Intended outcome: A production-ready local tool that accepts any codebase directory, indexes it into a hybrid vector+graph store, and answers │
│ natural-language questions via a streaming chat UI. │
│ │
│ --- │
│ Finalized Technology Stack │
│ Component: LLM │
│ Technology: qwen2.5-coder:14b via Ollama │
│ Rationale: Best code comprehension per memory dollar; 128K context; ~10GB VRAM │
│ ──────────────────────────────────────── │
│ Component: Embeddings │
│ Technology: nomic-embed-text via Ollama │
│ Rationale: Zero extra setup; 8192-token window; 768-dim; competitive with GraphCodeBERT on code search │
│ ──────────────────────────────────────── │
│ Component: Vector DB │
│ Technology: ChromaDB 0.6.x (embedded) │
│ Rationale: 4x faster Rust rewrite; zero config; no network; persistent to disk │
│ ──────────────────────────────────────── │
│ Component: Graph DB │
│ Technology: Neo4j 5.26 Community (Docker) │
│ Rationale: Most mature; Cypher queries; built-in visual browser; free CE license │
│ ──────────────────────────────────────── │
│ Component: Code Parser │
│ Technology: Tree-sitter (tree-sitter-languages 1.10.2) │
│ Rationale: 40+ languages; incremental; exact AST node boundaries │
│ ──────────────────────────────────────── │
│ Component: RAG Framework │
│ Technology: LlamaIndex 0.12.x (retrieval) + LangGraph 0.3.x (agent routing) │
│ Rationale: LlamaIndex for superior retrieval; LangGraph for conditional query planning │
│ ──────────────────────────────────────── │
│ Component: Keyword Search │
│ Technology: rank-bm25 │
│ Rationale: In-process, no server; camelCase/snake_case-aware tokenization │
│ ──────────────────────────────────────── │
│ Component: Reranker │
│ Technology: cross-encoder/ms-marco-MiniLM-L-6-v2 (sentence-transformers) │
│ Rationale: Best latency/accuracy tradeoff; optional via env flag │
│ ──────────────────────────────────────── │
│ Component: API │
│ Technology: FastAPI + uvicorn │
│ Rationale: Async-native; SSE streaming; OpenAPI docs │
│ ──────────────────────────────────────── │
│ Component: Chat UI │
│ Technology: Chainlit 2.3.x │
│ Rationale: Purpose-built for streaming LLM chat; collapsible source refs; no JS required │
│ ──────────────────────────────────────── │
│ Component: Config │
│ Technology: Pydantic Settings │
│ Rationale: Type-safe; loaded from .env │
│ Key Architectural Decision — LazyGraphRAG pattern: The knowledge graph is built from deterministic AST analysis (Tree-sitter), NOT LLM-based entity │
│ extraction. LLMs are invoked only at query time. This makes indexing ~50x cheaper/faster than Microsoft GraphRAG while retaining graph traversal │
│ benefits for structural queries. │
│ │
│ --- │
│ Project Directory Structure │
│ │
│ graph-rag/ │
│ ├── claude.md # (exists) — update with final decisions │
│ ├── docker-compose.yml # Neo4j + app services │
│ ├── pyproject.toml # Python 3.11+, ruff, mypy │
│ ├── requirements.txt # Pinned production deps │
│ ├── requirements-dev.txt # pytest, ruff, mypy │
│ ├── .env.example # All env vars documented │
│ ├── Dockerfile │
│ │ │
│ ├── config/ │
│ │ ├── settings.py # Pydantic BaseSettings │
│ │ └── logging.yaml │
│ │ │
│ ├── src/ │
│ │ ├── ingestion/ │
│ │ │ ├── file_walker.py # rglob + .gitignore (pathspec) │
│ │ │ ├── language_detector.py # extension map + shebang fallback │
│ │ │ ├── models.py # CodeChunk, ParseResult, FunctionInfo, ClassInfo, ImportInfo │
│ │ │ ├── parsers/ │
│ │ │ │ ├── base_parser.py # Abstract: parse(path) -> ParseResult │
│ │ │ │ ├── python_parser.py # Tree-sitter Python │
│ │ │ │ ├── javascript_parser.py # Tree-sitter JS + TS │
│ │ │ │ ├── generic_parser.py # Fallback: raw text │
│ │ │ │ └── parser_registry.py # ext -> parser mapping │
│ │ │ └── chunkers/ │
│ │ │ ├── ast_chunker.py # Chunk at function/class AST boundaries │
│ │ │ └── sliding_window.py # Fallback for unsupported languages │
│ │ │ │
│ │ ├── graph/ │
│ │ │ ├── extractor.py # ParseResult -> nodes + edges (AST-based, no LLM) │
│ │ │ ├── neo4j_client.py # Async driver wrapper; MERGE-based upserts │
│ │ │ ├── graph_builder.py # Orchestrates extractor -> neo4j (batched UNWIND) │
│ │ │ ├── schema.py # Cypher DDL: constraints, full-text + range indexes │
│ │ │ └── queries/ │
│ │ │ ├── dependency_queries.py # callers/callees, import chain, module graph │
│ │ │ ├── auth_queries.py # auth-related function traversal (depth 3) │
│ │ │ └── api_queries.py # route handlers, middleware, endpoint deps │
│ │ │ │
│ │ ├── embeddings/ │
│ │ │ ├── base_embedder.py # Abstract: embed(texts) -> List[List[float]] │
│ │ │ ├── ollama_embedder.py # nomic-embed-text; batched; hash-cache in SQLite │
│ │ │ ├── hf_embedder.py # GraphCodeBERT optional upgrade │
│ │ │ └── embedder_factory.py # Returns embedder from EMBED_PROVIDER env var │
│ │ │ │
│ │ ├── storage/ │
│ │ │ ├── chroma_store.py # PersistentClient; cosine distance; multi-codebase │
│ │ │ ├── bm25_index.py # rank_bm25; camelCase tokenizer; pickle persistence │
│ │ │ └── index_manager.py # asyncio.gather over chroma + bm25 + neo4j writes │
│ │ │ │
│ │ ├── retrieval/ │
│ │ │ ├── vector_retriever.py # ChromaDB semantic search │
│ │ │ ├── bm25_retriever.py # Keyword search │
│ │ │ ├── graph_retriever.py # Cypher traversal; keyword-matched query routing │
│ │ │ ├── hybrid_retriever.py # RRF fusion; graph results weighted 1.5x for structural │
│ │ │ ├── reranker.py # Cross-encoder; optional via ENABLE_RERANKER=true │
│ │ │ └── context_builder.py # Dedup, sort by file/line, format with code fences │
│ │ │ │
│ │ ├── llm/ │
│ │ │ ├── ollama_client.py # AsyncClient; stream_chat(); complete() │
│ │ │ └── prompt_templates.py # System prompt; code analysis user template │
│ │ │ │
│ │ ├── agents/ │
│ │ │ ├── state.py # LangGraph TypedDict state schema │
│ │ │ ├── query_planner.py # Classify: STRUCTURAL / SEMANTIC / HYBRID │
│ │ │ ├── graph_agent.py # Graph retrieval node │
│ │ │ └── synthesis_agent.py # Final answer generation node │
│ │ │ │
│ │ ├── pipeline/ │
│ │ │ ├── indexing_pipeline.py # FileWalker->Parser->Chunker->IndexManager; progress │
│ │ │ ├── query_pipeline.py # LangGraph agent orchestration │
│ │ │ └── progress_tracker.py # rich.progress bars │
│ │ │ │
│ │ └── api/ │
│ │ ├── fastapi_app.py # POST /index, POST /query (SSE), GET /status, GET /health │
│ │ ├── chainlit_app.py # @cl.on_message; streaming; source references │
│ │ └── schemas.py # Pydantic request/response models │
│ │ │
│ ├── tests/ │
│ │ ├── conftest.py # Fixtures: ephemeral ChromaDB, test Neo4j, sample code │
│ │ ├── unit/ │
│ │ │ ├── test_parsers.py │
│ │ │ ├── test_chunkers.py │
│ │ │ ├── test_extractor.py │
│ │ │ └── test_hybrid_retriever.py │
│ │ ├── integration/ │
│ │ │ ├── test_indexing_pipeline.py │
│ │ │ └── test_query_pipeline.py │
│ │ └── fixtures/sample_codebase/ # Small synthetic auth.py, api.py, models.py │
│ │ │
│ ├── scripts/ │
│ │ ├── pull_ollama_models.sh # ollama pull nomic-embed-text + qwen2.5-coder:14b │
│ │ └── setup_neo4j.sh # Wait for healthcheck, apply schema constraints │
│ │ │
│ └── data/ # gitignored │
│ ├── chroma_db/ │
│ ├── bm25_index/ │
│ └── codebases/ │
│ │
│ --- │
│ Requirements (pinned) │
│ │
│ # Core framework │
│ llama-index-core==0.12.2 │
│ llama-index-graph-stores-neo4j==0.3.2 │
│ llama-index-llms-ollama==0.4.2 │
│ llama-index-embeddings-ollama==0.4.1 │
│ langgraph==0.3.5 │
│ langchain-core==0.3.40 │
│ │
│ # Parsing │
│ tree-sitter==0.23.2 │
│ tree-sitter-languages==1.10.2 │
│ │
│ # Vector store │
│ chromadb==0.6.3 │
│ │
│ # Graph database │
│ neo4j==5.28.1 │
│ │
│ # Embeddings (optional GraphCodeBERT upgrade) │
│ sentence-transformers==3.4.1 │
│ │
│ # Keyword search │
│ rank-bm25==0.2.2 │
│ │
│ # LLM client │
│ ollama==0.4.7 │
│ │
│ # API + UI │
│ fastapi==0.115.8 │
│ uvicorn[standard]==0.34.0 │
│ chainlit==2.3.0 │
│ pydantic==2.10.6 │
│ pydantic-settings==2.7.1 │
│ │
│ # Utilities │
│ rich==13.9.4 │
│ python-dotenv==1.0.1 │
│ httpx==0.28.1 │
│ tenacity==9.0.0 │
│ pathspec==0.12.1 │
│ watchdog==6.0.0 # Phase 4: --watch mode │
│ │
│ --- │
│ Neo4j Graph Schema │
│ │
│ Node Types │
│ │
│ (:File { path, relative_path, language, line_count, module_name }) │
│ (:Module { name, path, is_package }) │
│ (:Class { name, qualified_name, file_path, start_line, end_line, │
│ docstring, is_abstract, decorators }) │
│ (:Function { name, qualified_name, file_path, start_line, end_line, │
│ signature, docstring, is_async, is_method, │
│ decorators, parameters, return_type }) │
│ (:Import { module, alias, imported_names }) │
│ (:Chunk { chunk_id, content, file_path, start_line, end_line, chunk_type }) │
│ │
│ Relationship Types │
│ │
│ (:Module)-[:CONTAINS_FILE]->(:File) │
│ (:File)-[:DEFINES_CLASS]->(:Class) │
│ (:File)-[:DEFINES_FUNCTION]->(:Function) │
│ (:Class)-[:HAS_METHOD]->(:Function) │
│ (:Class)-[:INHERITS_FROM]->(:Class) │
│ (:File)-[:HAS_IMPORT]->(:Import) │
│ (:File)-[:IMPORTS_FROM { import_type }]->(:File) │
│ (:Function)-[:CALLS { line, is_conditional }]->(:Function) │
│ (:Function|:Class|:File)-[:REPRESENTED_BY]->(:Chunk) │
│ │
│ Indexes (applied at startup via graph/schema.py) │
│ │
│ CREATE CONSTRAINT file_path_unique FOR (f:File) REQUIRE f.path IS UNIQUE; │
│ CREATE CONSTRAINT function_qualified_unique FOR (fn:Function) REQUIRE fn.qualified_name IS UNIQUE; │
│ CREATE CONSTRAINT chunk_id_unique FOR (ch:Chunk) REQUIRE ch.chunk_id IS UNIQUE; │
│ CREATE FULLTEXT INDEX chunk_content_index FOR (ch:Chunk) ON EACH [ch.content]; │
│ CREATE FULLTEXT INDEX function_name_index FOR (fn:Function) ON EACH [fn.name, fn.docstring]; │
│ CREATE INDEX file_language_index FOR (f:File) ON (f.language); │
│ │
│ --- │
│ ChromaDB Collections │
│ Collection: code_chunks │
│ Content: One entry per AST-chunked unit │
│ Key Metadata: chunk_id, file_path, language, chunk_type, entity_name, start_line, end_line, parent_class, decorators, codebase_id │
│ ──────────────────────────────────────── │
│ Collection: file_summaries │
│ Content: One per file: first 100 lines + all signatures │
│ Key Metadata: file_path, language, codebase_id │
│ ──────────────────────────────────────── │
│ Collection: docstrings │
│ Content: One per function/class with a docstring │
│ Key Metadata: entity_name, file_path, codebase_id │
│ --- │
│ Phased Implementation Plan │
│ │
│ Phase 1 — Foundation & Parsing │
│ │
│ Goal: Runnable skeleton, parsing pipeline working end-to-end; nothing stored yet. │
│ │
│ 1. pyproject.toml — Python 3.11+, ruff, mypy, pytest config │
│ 2. config/settings.py — Pydantic BaseSettings; fields: OLLAMA_BASE_URL, OLLAMA_EMBED_MODEL (default: nomic-embed-text), OLLAMA_LLM_MODEL (default: │
│ qwen2.5-coder:14b), NEO4J_URI/USER/PASSWORD, CHROMA_PERSIST_DIR, CODEBASE_ROOT, EMBED_PROVIDER, ENABLE_RERANKER │
│ 3. src/ingestion/models.py — Core dataclasses: CodeChunk, ParseResult, FunctionInfo, ClassInfo, ImportInfo │
│ 4. src/ingestion/file_walker.py — pathlib.rglob + pathspec for .gitignore; skip node_modules, **pycache**, .git, binaries │
│ 5. src/ingestion/language_detector.py — Extension map; shebang fallback │
│ 6. src/ingestion/parsers/ — Base + Python + Generic + Registry │
│ 7. src/ingestion/chunkers/ast_chunker.py — Per function/class; context prepend ([File: ...] [Class: ...] [Function: ...]); sliding window fallback for │
│ blocks > 512 tokens │
│ 8. Unit tests against tests/fixtures/sample_codebase/ │
│ 9. docker-compose.yml — Neo4j 5.26-community with healthcheck, persistent volume │
│ │
│ Deliverable: python -m src.ingestion.file_walker /path/to/repo prints all detected chunks with metadata. │
│ │
│ --- │
│ Phase 2 — Storage & Basic RAG │
│ │
│ Goal: Full indexing pipeline; simple vector+BM25 hybrid queries return results. │
│ │
│ 1. src/embeddings/ollama_embedder.py — ollama.AsyncClient; batch 32 chunks; SQLite hash-cache to skip re-embedding unchanged code; tenacity retry │
│ 2. src/storage/chroma_store.py — chromadb.PersistentClient; cosine distance; codebase_id metadata filter │
│ 3. src/storage/bm25_index.py — BM25Okapi; camelCase + snake_case tokenizer; pickle persistence to data/bm25_index/ │
│ 4. src/storage/index_manager.py — asyncio.gather across chroma + bm25 writes │
│ 5. src/pipeline/indexing_pipeline.py — Manifest JSON (file hash tracking for incremental re-index); rich.progress display │
│ 6. src/retrieval/vector_retriever.py, bm25_retriever.py │
│ 7. src/retrieval/hybrid_retriever.py — RRF fusion: score = 1/(60+rank_v) + 1/(60+rank_b) │
│ 8. src/retrieval/context_builder.py — Dedup by chunk_id; sort by file/line; markdown code fences with file headers │
│ 9. src/llm/ollama_client.py + prompt_templates.py │
│ 10. Basic src/pipeline/query_pipeline.py (no graph yet) │
│ 11. src/api/fastapi_app.py — POST /index (background task), POST /query (SSE), GET /status, GET /health │
│ │
│ Deliverable: curl -X POST /query -d '{"question":"..."}' streams an answer from local Ollama. │
│ │
│ --- │
│ Phase 3 — Graph RAG Enhancement │
│ │
│ Goal: Neo4j populated; graph traversal added; LangGraph agent routes queries. │
│ │
│ 1. src/graph/extractor.py — Deterministic entity/edge extraction from ParseResult; first pass collects all qualified names; second pass resolves CALLS │
│ edges │
│ 2. src/graph/schema.py — All CREATE CONSTRAINT / INDEX Cypher run at startup │
│ 3. src/graph/neo4j_client.py — neo4j.AsyncGraphDatabase.driver; MERGE-based upserts; batched UNWIND writes (100 nodes/tx) │
│ 4. src/graph/graph_builder.py — Integrate into indexing pipeline │
│ 5. src/graph/queries/ — Pre-written Cypher for: callers/callees, auth flow (CONTAINS 'auth|token|jwt|login', depth 3), route handlers (decorator │
│ matching), module dependency graph │
│ 6. src/retrieval/graph_retriever.py — Keyword-to-Cypher routing; fallback BFS from best-matched Function node │
│ 7. src/retrieval/reranker.py — cross-encoder/ms-marco-MiniLM-L-6-v2; gated by ENABLE_RERANKER=true │
│ 8. Update hybrid_retriever.py — Add graph signal; weight 1.5x for STRUCTURAL queries │
│ 9. src/agents/state.py + query_planner.py + LangGraph workflow — Nodes: plan_query → [branch] → retrieve_semantic/retrieve_structural → merge → rerank │
│ → build_context → generate │
│ 10. Update query_pipeline.py to use LangGraph agent │
│ │
│ Deliverable: "How does authentication work?" returns graph-traversal-enriched answer tracing the full auth call chain. │
│ │
│ --- │
│ Phase 4 — Multi-Language & Advanced Features │
│ │
│ Goal: JavaScript/TypeScript support; late chunking; --watch mode; GraphCodeBERT option. │
│ │
│ 1. src/ingestion/parsers/javascript_parser.py — Tree-sitter JS + TS; InterfaceInfo model; (:Class)-[:IMPLEMENTS]->(:Interface) Neo4j edge │
│ 2. Context-enriched chunking in ast_chunker.py — Prepend class context + docstring to method chunks (approximates late chunking without token-level │
│ embeddings) │
│ 3. src/embeddings/hf_embedder.py — microsoft/graphcodebert-base via sentence-transformers; activated by EMBED_PROVIDER=graphcodebert │
│ 4. (:Module) node population in graph_builder.py — Python: dirs with **init**.py; JS: dirs with index.js or package.json │
│ 5. get_module_dependency_graph() Cypher query + GET /graph/dependencies FastAPI endpoint (returns {nodes, edges} JSON for D3.js) │
│ 6. GET /graph/functions/{name}/callers and /callees endpoints │
│ 7. --watch mode in indexing_pipeline.py using watchdog │
│ │
│ Deliverable: JavaScript repos index correctly; architecture graph endpoint usable by any visualization tool. │
│ │
│ --- │
│ Phase 5 — Polish & Production Ready │
│ │
│ Goal: Full Chainlit UI; Docker; performance tuning; documentation. │
│ │
│ 1. src/api/chainlit_app.py — @cl.on_message; streaming via stream_token(); source references as cl.Text expandable elements; codebase selector in │
│ sidebar; optional @cl.password_auth_callback │
│ 2. Performance tuning: │
│ - File parsing: asyncio.Semaphore(CPU_COUNT * 2) for concurrent parse │
│ - Embedding: 4 concurrent batches of 32 via asyncio.gather │
│ - Neo4j: UNWIND batches of 100 nodes per transaction │
│ 3. GET /health — Tests Ollama (single token gen), Neo4j (connection ping), ChromaDB; returns per-service JSON status │
│ 4. Structured logging in all modules via logging.yaml │
│ 5. scripts/pull_ollama_models.sh + scripts/setup_neo4j.sh │
│ 6. Final Dockerfile (python:3.11-slim); docker-compose.yml note: Ollama runs on host, not Docker, to avoid GPU passthrough complexity; │
│ host.docker.internal routes container → host Ollama │
│ │
│ Deliverable: docker compose up brings Neo4j + app; Chainlit chat UI accessible at localhost:8001. │
│ │
│ --- │
│ Query Data Flow (summary) │
│ │
│ "How does authentication work?" │
│ │ │
│ ▼ │
│ LangGraph: query_planner → detects "auth" → STRUCTURAL, needs_graph=True │
│ │ │
│ ├── Vector: embed query → ChromaDB top-20 by cosine sim │
│ ├── BM25: tokenize query → rank_bm25 top-20 │
│ └── Graph: auth_queries.py → MATCH Function WHERE name CONTAINS auth/token/jwt │
│ → OPTIONAL MATCH CALLS*1..3 traversal │
│ │ │
│ ▼ │
│ RRF Fusion: 1/(60+rank_v) + 1/(60+rank_b) + 1.5\*(1/(60+rank_g)) → top-15 │
│ │ │
│ ▼ (if ENABLE_RERANKER=true) │
│ Cross-encoder: ms-marco-MiniLM-L-6-v2 → top-8 │
│ │ │
│ ▼ │
│ Context builder: sort by file/line, format with code fences + file headers (~3000 tokens) │
│ │ │
│ ▼ │
│ Ollama: qwen2.5-coder:14b → streaming answer with file citations │
│ │
│ --- │
│ Files to Create/Modify │
│ ┌─────────────────────────┬───────────────────────────────────────────────┐ │
│ │ File │ Action │ │
│ ├─────────────────────────┼───────────────────────────────────────────────┤ │
│ │ claude.md │ Update with finalized stack decisions │ │
│ ├─────────────────────────┼───────────────────────────────────────────────┤ │
│ │ docker-compose.yml │ Create (Neo4j + app) │ │
│ ├─────────────────────────┼───────────────────────────────────────────────┤ │
│ │ pyproject.toml │ Create │ │
│ ├─────────────────────────┼───────────────────────────────────────────────┤ │
│ │ requirements.txt │ Create (pinned above) │ │
│ ├─────────────────────────┼───────────────────────────────────────────────┤ │
│ │ .env.example │ Create │ │
│ ├─────────────────────────┼───────────────────────────────────────────────┤ │
│ │ Dockerfile │ Create │ │
│ ├─────────────────────────┼───────────────────────────────────────────────┤ │
│ │ config/settings.py │ Create │ │
│ ├─────────────────────────┼───────────────────────────────────────────────┤ │
│ │ src/ingestion/models.py │ Create first (all other modules depend on it) │ │
│ ├─────────────────────────┼───────────────────────────────────────────────┤ │
│ │ All src/ modules │ Create per phase order │ │
│ ├─────────────────────────┼───────────────────────────────────────────────┤ │
│ │ tests/ │ Create alongside each phase │ │
│ ├─────────────────────────┼───────────────────────────────────────────────┤ │
│ │ scripts/ │ Create in Phase 5 │ │
│ └─────────────────────────┴───────────────────────────────────────────────┘ │
│ --- │
│ Verification │
│ ┌────────────────────────────────────┬──────────────────────────────────────────────────────────────────────┐ │
│ │ Check │ Method │ │
│ ├────────────────────────────────────┼──────────────────────────────────────────────────────────────────────┤ │
│ │ Indexing speed < 10 min / 100k LOC │ time python -m src.pipeline.indexing_pipeline --path ./test-repo │ │
│ ├────────────────────────────────────┼──────────────────────────────────────────────────────────────────────┤ │
│ │ Query latency < 5s (no reranker) │ Chainlit first-token timestamp │ │
│ ├────────────────────────────────────┼──────────────────────────────────────────────────────────────────────┤ │
│ │ RAM < 8GB during indexing │ htop │ │
│ ├────────────────────────────────────┼──────────────────────────────────────────────────────────────────────┤ │
│ │ > 90% functions captured in graph │ MATCH (f:Function) RETURN count(f) vs manual count │ │
│ ├────────────────────────────────────┼──────────────────────────────────────────────────────────────────────┤ │
│ │ Zero external network calls │ tcpdump -i any 'not host 127.0.0.1 and not host ::1' during full run │ │
│ ├────────────────────────────────────┼──────────────────────────────────────────────────────────────────────┤ │
│ │ Streaming works │ curl -N -X POST localhost:8000/query -d '{"question":"..."}' │ │
│ ├────────────────────────────────────┼──────────────────────────────────────────────────────────────────────┤ │
│ │ Neo4j browser accessible │ http://localhost:7474 │ │
│ ├────────────────────────────────────┼──────────────────────────────────────────────────────────────────────┤ │
│ │ Chainlit UI accessible │ http://localhost:8001 │ │
│ └────────────────────────────────────┴──────────────────────────────────────────────────────────────────────┘ │
╰─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
