"""Async Neo4j driver wrapper with MERGE-based upserts."""
from __future__ import annotations

import logging
from typing import Any, Optional

from neo4j import AsyncGraphDatabase, AsyncDriver

from config.settings import settings

logger = logging.getLogger(__name__)


class Neo4jClient:
    def __init__(
        self,
        uri: Optional[str] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
    ):
        self._uri = uri or settings.neo4j_uri
        self._user = user or settings.neo4j_user
        self._password = password or settings.neo4j_password
        self._driver: Optional[AsyncDriver] = None

    @property
    def driver(self) -> AsyncDriver:
        if self._driver is None:
            self._driver = AsyncGraphDatabase.driver(
                self._uri,
                auth=(self._user, self._password),
                max_connection_pool_size=50,
            )
        return self._driver

    async def verify_connectivity(self):
        await self.driver.verify_connectivity()
        logger.debug("Neo4j connectivity verified")

    async def close(self):
        if self._driver:
            await self._driver.close()
            self._driver = None

    async def run_query(
        self, query: str, params: dict, database: str = "neo4j"
    ) -> list[dict]:
        """Run a single Cypher query and return list of record dicts."""
        async with self.driver.session(database=database) as session:
            result = await session.run(query, params)
            records = await result.data()
            return records

    async def run_write_query(
        self, query: str, params: dict, database: str = "neo4j"
    ) -> list[dict]:
        """Run a write transaction."""
        async with self.driver.session(database=database) as session:
            result = await session.execute_write(
                lambda tx: tx.run(query, params).data()
            )
            return result

    async def upsert_nodes_batch(
        self,
        label: str,
        nodes: list[dict],
        merge_key: str,
        batch_size: int = 100,
    ) -> int:
        """Batch UNWIND upsert nodes."""
        if not nodes:
            return 0
        total = 0
        for i in range(0, len(nodes), batch_size):
            batch = nodes[i:i + batch_size]
            query = f"""
            UNWIND $batch AS props
            MERGE (n:{label} {{{merge_key}: props.{merge_key}}})
            SET n += props
            """
            await self.run_write_query(query, {"batch": batch})
            total += len(batch)
        return total

    async def upsert_relationships_batch(
        self,
        relationships: list[dict],
        batch_size: int = 100,
    ) -> int:
        """Batch upsert relationships.

        Each dict: {from_label, from_key, from_val, to_label, to_key, to_val, rel_type, props}
        """
        if not relationships:
            return 0

        # Group by relationship type
        by_type: dict[str, list[dict]] = {}
        for rel in relationships:
            rtype = rel["rel_type"]
            by_type.setdefault(rtype, []).append(rel)

        total = 0
        for rel_type, rels in by_type.items():
            for i in range(0, len(rels), batch_size):
                batch = rels[i:i + batch_size]
                # Use first item to determine node labels/keys
                fl = batch[0]["from_label"]
                fk = batch[0]["from_key"]
                tl = batch[0]["to_label"]
                tk = batch[0]["to_key"]
                query = f"""
                UNWIND $batch AS rel
                MATCH (a:{fl} {{{fk}: rel.from_val}})
                MATCH (b:{tl} {{{tk}: rel.to_val}})
                MERGE (a)-[r:{rel_type}]->(b)
                SET r += rel.props
                """
                await self.run_write_query(query, {"batch": batch})
                total += len(batch)
        return total
