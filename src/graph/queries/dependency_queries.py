"""Pre-written Cypher queries for dependency analysis."""
from __future__ import annotations

from typing import Optional


async def get_callers(
    client, function_name: str, codebase_id: Optional[str] = None
) -> list[dict]:
    """Get all functions that call the named function."""
    cypher = """
    MATCH (caller:Function)-[:CALLS]->(callee:Function)
    WHERE callee.name = $name
      AND ($codebase_id IS NULL OR callee.codebase_id = $codebase_id)
    RETURN caller.name AS caller_name,
           caller.qualified_name AS caller_qualified,
           caller.file_path AS file_path,
           caller.start_line AS start_line
    ORDER BY file_path, start_line
    """
    return await client.run_query(cypher, {"name": function_name, "codebase_id": codebase_id})


async def get_callees(
    client, function_name: str, codebase_id: Optional[str] = None
) -> list[dict]:
    """Get all functions called by the named function."""
    cypher = """
    MATCH (caller:Function)-[:CALLS]->(callee:Function)
    WHERE caller.name = $name
      AND ($codebase_id IS NULL OR caller.codebase_id = $codebase_id)
    RETURN callee.name AS callee_name,
           callee.qualified_name AS callee_qualified,
           callee.file_path AS file_path,
           callee.start_line AS start_line
    ORDER BY file_path, start_line
    """
    return await client.run_query(cypher, {"name": function_name, "codebase_id": codebase_id})


async def get_module_dependencies(
    client, codebase_id: Optional[str] = None
) -> list[dict]:
    """Get module-level dependency list."""
    cypher = """
    MATCH (f1:File)-[:HAS_IMPORT]->(i:Import)
    WHERE ($codebase_id IS NULL OR f1.codebase_id = $codebase_id)
    RETURN f1.relative_path AS from_file,
           i.module AS imported_module,
           i.imported_names AS names
    ORDER BY from_file, imported_module
    LIMIT 500
    """
    return await client.run_query(cypher, {"codebase_id": codebase_id})


async def get_module_dependency_graph(
    client, codebase_id: Optional[str] = None
) -> dict:
    """Return {nodes, edges} for dependency graph visualization."""
    # Get all files as nodes
    nodes_query = """
    MATCH (f:File)
    WHERE ($codebase_id IS NULL OR f.codebase_id = $codebase_id)
    RETURN f.path AS id,
           f.relative_path AS label,
           f.language AS language,
           f.line_count AS line_count
    """
    # Get import edges
    edges_query = """
    MATCH (f1:File)-[:IMPORTS_FROM]->(f2:File)
    WHERE ($codebase_id IS NULL OR f1.codebase_id = $codebase_id)
    RETURN f1.path AS source, f2.path AS target, 'imports' AS type
    LIMIT 1000
    """
    nodes_raw = await client.run_query(nodes_query, {"codebase_id": codebase_id})
    edges_raw = await client.run_query(edges_query, {"codebase_id": codebase_id})

    return {
        "nodes": [{"id": r["id"], "label": r["label"], "language": r.get("language", ""), "line_count": r.get("line_count", 0)} for r in nodes_raw],
        "edges": [{"source": r["source"], "target": r["target"], "type": r["type"]} for r in edges_raw],
    }
