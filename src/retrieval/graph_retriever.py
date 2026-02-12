"""Graph-based retriever using Neo4j Cypher traversal."""
from __future__ import annotations

import logging
import re
from typing import Optional

logger = logging.getLogger(__name__)

# Keywords that suggest structural/graph queries
AUTH_KEYWORDS = {"auth", "token", "jwt", "login", "logout", "password", "session", "credential"}
API_KEYWORDS = {"route", "endpoint", "api", "handler", "middleware", "request", "response"}
DEPENDENCY_KEYWORDS = {"import", "depend", "call", "caller", "callee", "module", "package"}


def _detect_query_intent(query: str) -> dict:
    lower = query.lower()
    tokens = set(re.findall(r"\w+", lower))
    return {
        "is_auth": bool(tokens & AUTH_KEYWORDS),
        "is_api": bool(tokens & API_KEYWORDS),
        "is_dependency": bool(tokens & DEPENDENCY_KEYWORDS),
    }


class GraphRetriever:
    def __init__(self, neo4j_client=None):
        self._client = neo4j_client

    async def retrieve(
        self,
        query: str,
        n_results: int = 20,
        codebase_id: Optional[str] = None,
    ) -> list[dict]:
        if self._client is None:
            return []

        intent = _detect_query_intent(query)
        results = []

        try:
            if intent["is_auth"]:
                results = await self._auth_query(codebase_id)
            elif intent["is_api"]:
                results = await self._api_query(codebase_id)
            elif intent["is_dependency"]:
                results = await self._dependency_query(query, codebase_id)
            else:
                results = await self._function_keyword_query(query, codebase_id)
        except Exception as e:
            logger.warning("Graph retrieval failed: %s", e)

        logger.debug("Graph retriever returned %d results", len(results))
        return results[:n_results]

    async def _auth_query(self, codebase_id: Optional[str]) -> list[dict]:
        from src.graph.queries.auth_queries import get_auth_functions
        return await get_auth_functions(self._client, codebase_id)

    async def _api_query(self, codebase_id: Optional[str]) -> list[dict]:
        from src.graph.queries.api_queries import get_api_endpoints
        return await get_api_endpoints(self._client, codebase_id)

    async def _dependency_query(self, query: str, codebase_id: Optional[str]) -> list[dict]:
        from src.graph.queries.dependency_queries import get_module_dependencies
        return await get_module_dependencies(self._client, codebase_id)

    async def _function_keyword_query(self, query: str, codebase_id: Optional[str]) -> list[dict]:
        """Full-text search on function names and docstrings."""
        keywords = re.findall(r"\w+", query.lower())
        keyword_str = " ".join(keywords[:5])  # Limit to 5 keywords

        cypher = """
        CALL db.index.fulltext.queryNodes('function_name_index', $keyword)
        YIELD node, score
        WHERE ($codebase_id IS NULL OR node.file_path CONTAINS $codebase_id)
        RETURN node.name AS name,
               node.qualified_name AS qualified_name,
               node.file_path AS file_path,
               node.start_line AS start_line,
               node.end_line AS end_line,
               node.docstring AS docstring,
               node.signature AS signature,
               score
        ORDER BY score DESC
        LIMIT 20
        """
        try:
            records = await self._client.run_query(
                cypher,
                {"keyword": keyword_str, "codebase_id": codebase_id},
            )
            return self._records_to_results(records)
        except Exception as e:
            logger.warning("Full-text function query failed: %s", e)
            return []

    def _records_to_results(self, records: list[dict]) -> list[dict]:
        results = []
        for r in records:
            content_parts = []
            if r.get("signature"):
                content_parts.append(f"def {r['signature']}")
            if r.get("docstring"):
                content_parts.append(f'    """{r["docstring"]}"""')
            results.append({
                "content": "\n".join(content_parts) or r.get("name", ""),
                "metadata": {
                    "file_path": r.get("file_path", ""),
                    "entity_name": r.get("qualified_name", r.get("name", "")),
                    "start_line": r.get("start_line", 0),
                    "end_line": r.get("end_line", 0),
                    "source": "graph",
                },
                "score": float(r.get("score", 1.0)),
            })
        return results
