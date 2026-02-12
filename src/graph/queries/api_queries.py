"""Pre-written Cypher for API endpoint analysis."""
from __future__ import annotations

from typing import Optional

ROUTE_DECORATORS = ["route", "get", "post", "put", "delete", "patch",
                    "router", "app", "api_view", "endpoint"]


async def get_api_endpoints(
    client, codebase_id: Optional[str] = None
) -> list[dict]:
    """Find route handler functions by decorator patterns."""
    decorator_conditions = " OR ".join(
        f"ANY(d IN split(fn.decorators, ',') WHERE toLower(d) CONTAINS '{dec}')"
        for dec in ROUTE_DECORATORS
    )
    cypher = f"""
    MATCH (fn:Function)
    WHERE fn.decorators <> ''
      AND ({decorator_conditions})
      AND ($codebase_id IS NULL OR fn.codebase_id = $codebase_id)
    OPTIONAL MATCH (fn)-[:CALLS*1..2]->(dep:Function)
    WITH fn, collect(DISTINCT dep) AS dependencies
    RETURN fn.name AS name,
           fn.qualified_name AS qualified_name,
           fn.file_path AS file_path,
           fn.start_line AS start_line,
           fn.end_line AS end_line,
           fn.signature AS signature,
           fn.decorators AS decorators,
           fn.docstring AS docstring,
           fn.is_async AS is_async,
           [d IN dependencies | d.name] AS dep_names
    ORDER BY fn.file_path, fn.start_line
    LIMIT 50
    """
    records = await client.run_query(cypher, {"codebase_id": codebase_id})
    return _records_to_context(records)


def _records_to_context(records: list[dict]) -> list[dict]:
    results = []
    for r in records:
        content_parts = []
        if r.get("decorators"):
            for dec in r["decorators"].split(","):
                if dec.strip():
                    content_parts.append(f"@{dec.strip()}")
        async_prefix = "async " if r.get("is_async") else ""
        if r.get("signature"):
            content_parts.append(f"{async_prefix}def {r['signature']}")
        if r.get("docstring"):
            content_parts.append(f'    """{r["docstring"]}"""')
        if r.get("dep_names"):
            content_parts.append(f"    # Dependencies: {', '.join(r['dep_names'])}")

        results.append({
            "content": "\n".join(content_parts) or r.get("name", ""),
            "metadata": {
                "file_path": r.get("file_path", ""),
                "entity_name": r.get("qualified_name", r.get("name", "")),
                "start_line": r.get("start_line", 0),
                "end_line": r.get("end_line", 0),
                "source": "graph:api",
            },
            "score": 1.8,
        })
    return results
