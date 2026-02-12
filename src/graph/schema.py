"""Neo4j schema: constraints and indexes applied at startup."""
from __future__ import annotations

CONSTRAINTS = [
    "CREATE CONSTRAINT file_path_unique IF NOT EXISTS FOR (f:File) REQUIRE f.path IS UNIQUE",
    "CREATE CONSTRAINT function_qualified_unique IF NOT EXISTS FOR (fn:Function) REQUIRE fn.qualified_name IS UNIQUE",
    "CREATE CONSTRAINT chunk_id_unique IF NOT EXISTS FOR (ch:Chunk) REQUIRE ch.chunk_id IS UNIQUE",
    "CREATE CONSTRAINT class_qualified_unique IF NOT EXISTS FOR (c:Class) REQUIRE c.qualified_name IS UNIQUE",
    "CREATE CONSTRAINT module_name_unique IF NOT EXISTS FOR (m:Module) REQUIRE m.name IS UNIQUE",
]

INDEXES = [
    "CREATE INDEX file_language_index IF NOT EXISTS FOR (f:File) ON (f.language)",
    "CREATE INDEX function_file_index IF NOT EXISTS FOR (fn:Function) ON (fn.file_path)",
    "CREATE INDEX class_file_index IF NOT EXISTS FOR (c:Class) ON (c.file_path)",
]

FULLTEXT_INDEXES = [
    """CREATE FULLTEXT INDEX chunk_content_index IF NOT EXISTS
       FOR (ch:Chunk) ON EACH [ch.content]""",
    """CREATE FULLTEXT INDEX function_name_index IF NOT EXISTS
       FOR (fn:Function) ON EACH [fn.name, fn.docstring]""",
    """CREATE FULLTEXT INDEX class_name_index IF NOT EXISTS
       FOR (c:Class) ON EACH [c.name, c.docstring]""",
]


async def apply_schema(client) -> None:
    """Apply all constraints and indexes to Neo4j."""
    for stmt in CONSTRAINTS + INDEXES + FULLTEXT_INDEXES:
        try:
            await client.run_query(stmt, {})
        except Exception as e:
            # Ignore "already exists" errors
            if "already exists" not in str(e).lower() and "equivalent" not in str(e).lower():
                raise
