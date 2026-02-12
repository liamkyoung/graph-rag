"""Orchestrates extractor → Neo4j writes."""
from __future__ import annotations

import logging
from typing import Optional

from src.ingestion.models import ParseResult
from .extractor import extract_call_edges, extract_nodes_and_edges
from .neo4j_client import Neo4jClient
from .schema import apply_schema

logger = logging.getLogger(__name__)


class GraphBuilder:
    def __init__(
        self,
        codebase_id: str = "",
        codebase_root: Optional[str] = None,
        neo4j_client: Optional[Neo4jClient] = None,
        batch_size: int = 100,
    ):
        self.codebase_id = codebase_id
        self.codebase_root = codebase_root
        self._client = neo4j_client or Neo4jClient()
        self.batch_size = batch_size
        self._accumulated_results: list[ParseResult] = []

    async def initialize(self):
        """Connect to Neo4j and apply schema."""
        await self._client.verify_connectivity()
        await apply_schema(self._client)
        logger.info("Neo4j schema applied")

    async def build_from_parse_results(self, parse_results: list[ParseResult]):
        """Write all nodes and first-pass relationships to Neo4j."""
        file_nodes = []
        all_function_nodes = []
        all_class_nodes = []
        all_import_nodes = []
        all_relationships = []

        for pr in parse_results:
            extracted = extract_nodes_and_edges(
                pr,
                codebase_id=self.codebase_id,
                codebase_root=self.codebase_root,
            )
            file_nodes.append(extracted["file_node"])
            all_function_nodes.extend(extracted["function_nodes"])
            all_class_nodes.extend(extracted["class_nodes"])
            all_import_nodes.extend(extracted["import_nodes"])
            all_relationships.extend(extracted["relationships"])

        # Accumulate for call-edge resolution
        self._accumulated_results.extend(parse_results)

        try:
            # Write nodes
            if file_nodes:
                await self._client.upsert_nodes_batch("File", file_nodes, "path", self.batch_size)
            if all_function_nodes:
                await self._client.upsert_nodes_batch("Function", all_function_nodes, "qualified_name", self.batch_size)
            if all_class_nodes:
                await self._client.upsert_nodes_batch("Class", all_class_nodes, "qualified_name", self.batch_size)

            # Write structural relationships
            if all_relationships:
                await self._client.upsert_relationships_batch(all_relationships, self.batch_size)

            logger.info(
                "Written: %d files, %d functions, %d classes",
                len(file_nodes), len(all_function_nodes), len(all_class_nodes),
            )
        except Exception as e:
            logger.error("Graph write error: %s", e)

    async def finalize_call_edges(self):
        """Second pass: write CALLS edges after all nodes are written."""
        if not self._accumulated_results:
            return
        try:
            call_edges = extract_call_edges(self._accumulated_results, self.codebase_id)
            if call_edges:
                await self._client.upsert_relationships_batch(call_edges, self.batch_size)
                logger.info("Written %d CALLS edges", len(call_edges))
        except Exception as e:
            logger.warning("Call edge writing failed: %s", e)

    async def build_module_nodes(self):
        """Create Module nodes for Python packages (dirs with __init__.py)."""
        query = """
        MATCH (f:File {codebase_id: $codebase_id})
        WHERE f.language = 'python' AND f.relative_path ENDS WITH '__init__.py'
        WITH f, replace(f.relative_path, '/__init__.py', '') AS pkg_path
        MERGE (m:Module {name: $codebase_id + ':' + replace(pkg_path, '/', '.')})
        SET m.path = f.path,
            m.is_package = true,
            m.codebase_id = $codebase_id
        MERGE (m)-[:CONTAINS_FILE]->(f)
        RETURN count(m) AS modules_created
        """
        try:
            result = await self._client.run_query(query, {"codebase_id": self.codebase_id})
            if result:
                logger.info("Module nodes created: %d", result[0].get("modules_created", 0))
        except Exception as e:
            logger.warning("Module node creation failed: %s", e)

    async def close(self):
        await self._client.close()
