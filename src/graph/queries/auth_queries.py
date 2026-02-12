"""Pre-written Cypher for auth flow analysis."""
from __future__ import annotations

from typing import Optional


AUTH_KEYWORDS = ["auth", "token", "jwt", "login", "logout", "password", "session",
                 "credential", "bearer", "verify", "authenticate", "authorize"]


async def get_auth_functions(
    client, codebase_id: Optional[str] = None, depth: int = 3
) -> list[dict]:
    """Find auth-related functions and their call chains (depth 3)."""
    keyword_conditions = " OR ".join(
        f"toLower(fn.name) CONTAINS '{kw}' OR toLower(fn.docstring) CONTAINS '{kw}'"
        for kw in AUTH_KEYWORDS
    )
    cypher = f"""
    MATCH (fn:Function)
    WHERE ({keyword_conditions})
      AND ($codebase_id IS NULL OR fn.codebase_id = $codebase_id)
    OPTIONAL MATCH path = (fn)-[:CALLS*1..{depth}]->(callee:Function)
    WITH fn, collect(DISTINCT callee) AS callees
    RETURN fn.name AS name,
           fn.qualified_name AS qualified_name,
           fn.file_path AS file_path,
           fn.start_line AS start_line,
           fn.end_line AS end_line,
           fn.signature AS signature,
           fn.docstring AS docstring,
           [c IN callees | c.name] AS called_functions
    ORDER BY fn.file_path, fn.start_line
    LIMIT 50
    """
    records = await client.run_query(cypher, {"codebase_id": codebase_id})
    return _records_to_context(records)


def _records_to_context(records: list[dict]) -> list[dict]:
    results = []
    for r in records:
        content_parts = []
        if r.get("signature"):
            content_parts.append(f"def {r['signature']}")
        if r.get("docstring"):
            content_parts.append(f'    """{r["docstring"]}"""')
        if r.get("called_functions"):
            content_parts.append(f"    # Calls: {', '.join(r['called_functions'])}")

        results.append({
            "content": "\n".join(content_parts) or r.get("name", ""),
            "metadata": {
                "file_path": r.get("file_path", ""),
                "entity_name": r.get("qualified_name", r.get("name", "")),
                "start_line": r.get("start_line", 0),
                "end_line": r.get("end_line", 0),
                "source": "graph:auth",
            },
            "score": 2.0,  # Boost auth results
        })
    return results
