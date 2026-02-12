"""Extract graph nodes and edges from ParseResult (AST-based, no LLM)."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from src.ingestion.models import ParseResult

logger = logging.getLogger(__name__)


def _module_name_from_path(file_path: str, codebase_root: Optional[str] = None) -> str:
    """Derive Python module name from file path."""
    p = Path(file_path)
    if codebase_root:
        try:
            rel = p.relative_to(codebase_root)
            parts = list(rel.parts)
            if parts[-1] == "__init__.py":
                parts = parts[:-1]
            else:
                parts[-1] = parts[-1].replace(".py", "")
            return ".".join(parts)
        except ValueError:
            pass
    return p.stem


def extract_nodes_and_edges(
    parse_result: ParseResult,
    codebase_id: str = "",
    codebase_root: Optional[str] = None,
) -> dict:
    """Return {file_nodes, function_nodes, class_nodes, module_nodes,
               import_nodes, relationships}."""
    fp = parse_result.file_path
    lang = parse_result.language
    module_name = parse_result.module_name or _module_name_from_path(fp, codebase_root)

    file_node = {
        "path": fp,
        "relative_path": parse_result.relative_path,
        "language": lang,
        "line_count": parse_result.line_count,
        "module_name": module_name,
        "codebase_id": codebase_id,
    }

    function_nodes = []
    class_nodes = []
    relationships = []

    # Classes
    for cls in parse_result.classes:
        qname = f"{codebase_id}:{cls.qualified_name}" if codebase_id else cls.qualified_name
        cls_node = {
            "name": cls.name,
            "qualified_name": qname,
            "file_path": fp,
            "start_line": cls.start_line,
            "end_line": cls.end_line,
            "docstring": cls.docstring or "",
            "is_abstract": cls.is_abstract,
            "decorators": ",".join(cls.decorators),
            "codebase_id": codebase_id,
        }
        class_nodes.append(cls_node)

        # File DEFINES_CLASS
        relationships.append({
            "from_label": "File",
            "from_key": "path",
            "from_val": fp,
            "to_label": "Class",
            "to_key": "qualified_name",
            "to_val": qname,
            "rel_type": "DEFINES_CLASS",
            "props": {},
        })

        # Inheritance
        for base in cls.bases:
            # We'll resolve base qualified names in a second pass; use raw name for now
            base_qname = f"{codebase_id}:{base}" if codebase_id else base
            relationships.append({
                "from_label": "Class",
                "from_key": "qualified_name",
                "from_val": qname,
                "to_label": "Class",
                "to_key": "qualified_name",
                "to_val": base_qname,
                "rel_type": "INHERITS_FROM",
                "props": {},
            })

        # Methods
        for method in cls.methods:
            m_qname = f"{codebase_id}:{method.qualified_name}" if codebase_id else method.qualified_name
            fn_node = {
                "name": method.name,
                "qualified_name": m_qname,
                "file_path": fp,
                "start_line": method.start_line,
                "end_line": method.end_line,
                "signature": method.signature,
                "docstring": method.docstring or "",
                "is_async": method.is_async,
                "is_method": True,
                "decorators": ",".join(method.decorators),
                "parameters": ",".join(method.parameters),
                "return_type": method.return_type or "",
                "codebase_id": codebase_id,
            }
            function_nodes.append(fn_node)
            relationships.append({
                "from_label": "Class",
                "from_key": "qualified_name",
                "from_val": qname,
                "to_label": "Function",
                "to_key": "qualified_name",
                "to_val": m_qname,
                "rel_type": "HAS_METHOD",
                "props": {},
            })
            relationships.append({
                "from_label": "File",
                "from_key": "path",
                "from_val": fp,
                "to_label": "Function",
                "to_key": "qualified_name",
                "to_val": m_qname,
                "rel_type": "DEFINES_FUNCTION",
                "props": {},
            })

    # Top-level functions
    for fn in parse_result.functions:
        if fn.is_method:
            continue
        fn_qname = f"{codebase_id}:{fn.qualified_name}" if codebase_id else fn.qualified_name
        fn_node = {
            "name": fn.name,
            "qualified_name": fn_qname,
            "file_path": fp,
            "start_line": fn.start_line,
            "end_line": fn.end_line,
            "signature": fn.signature,
            "docstring": fn.docstring or "",
            "is_async": fn.is_async,
            "is_method": False,
            "decorators": ",".join(fn.decorators),
            "parameters": ",".join(fn.parameters),
            "return_type": fn.return_type or "",
            "codebase_id": codebase_id,
        }
        function_nodes.append(fn_node)
        relationships.append({
            "from_label": "File",
            "from_key": "path",
            "from_val": fp,
            "to_label": "Function",
            "to_key": "qualified_name",
            "to_val": fn_qname,
            "rel_type": "DEFINES_FUNCTION",
            "props": {},
        })

    # Imports
    import_nodes = []
    for imp in parse_result.imports:
        imp_node = {
            "module": imp.module,
            "alias": imp.alias or "",
            "imported_names": ",".join(imp.imported_names),
            "file_path": fp,
            "codebase_id": codebase_id,
        }
        import_nodes.append(imp_node)

    return {
        "file_node": file_node,
        "function_nodes": function_nodes,
        "class_nodes": class_nodes,
        "import_nodes": import_nodes,
        "relationships": relationships,
    }


def extract_call_edges(
    parse_results: list[ParseResult],
    codebase_id: str = "",
) -> list[dict]:
    """Second pass: resolve CALLS edges across all parse results.

    Builds a name→qualified_name index first, then links call sites.
    """
    # Build index: short_name → list of qualified_names
    name_index: dict[str, list[str]] = {}
    for pr in parse_results:
        all_fns = list(pr.functions)
        for cls in pr.classes:
            all_fns.extend(cls.methods)
        for fn in all_fns:
            qname = f"{codebase_id}:{fn.qualified_name}" if codebase_id else fn.qualified_name
            name_index.setdefault(fn.name, []).append(qname)

    edges = []
    for pr in parse_results:
        all_fns = list(pr.functions)
        for cls in pr.classes:
            all_fns.extend(cls.methods)
        for fn in all_fns:
            caller_qname = f"{codebase_id}:{fn.qualified_name}" if codebase_id else fn.qualified_name
            for callee_name in fn.calls:
                # Resolve short name (last segment of dotted name)
                short = callee_name.split(".")[-1]
                if short in name_index:
                    for callee_qname in name_index[short]:
                        edges.append({
                            "from_label": "Function",
                            "from_key": "qualified_name",
                            "from_val": caller_qname,
                            "to_label": "Function",
                            "to_key": "qualified_name",
                            "to_val": callee_qname,
                            "rel_type": "CALLS",
                            "props": {"is_conditional": False},
                        })
    return edges
