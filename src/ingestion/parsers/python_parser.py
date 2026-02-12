"""Tree-sitter based Python parser."""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Optional

from ..models import ClassInfo, FunctionInfo, ImportInfo, ParseResult
from .base_parser import BaseParser

logger = logging.getLogger(__name__)


def _try_tree_sitter_python():
    try:
        import tree_sitter_languages
        return tree_sitter_languages.get_parser("python")
    except Exception:
        return None


def _get_node_text(node, source: bytes) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _get_docstring(node, source: bytes) -> Optional[str]:
    """Extract docstring from the first expression statement in a body."""
    for child in node.children:
        if child.type == "block":
            for stmt in child.children:
                if stmt.type == "expression_statement":
                    for expr in stmt.children:
                        if expr.type == "string":
                            raw = _get_node_text(expr, source)
                            # Strip quotes
                            stripped = raw.strip("\"'")
                            if raw.startswith('"""') or raw.startswith("'''"):
                                stripped = raw[3:-3].strip()
                            return stripped
                    break
            break
    return None


def _extract_decorators(node, source: bytes) -> list[str]:
    decorators = []
    for child in node.children:
        if child.type == "decorator":
            decorators.append(_get_node_text(child, source).lstrip("@").strip())
    return decorators


def _extract_parameters(params_node, source: bytes) -> list[str]:
    params = []
    for child in params_node.children:
        if child.type in ("identifier", "typed_parameter", "default_parameter",
                          "typed_default_parameter", "list_splat_pattern",
                          "dictionary_splat_pattern"):
            params.append(_get_node_text(child, source))
    return params


def _extract_calls_from_body(node, source: bytes) -> list[str]:
    calls = []
    _walk_calls(node, source, calls)
    return list(set(calls))


def _walk_calls(node, source: bytes, result: list[str]):
    if node.type == "call":
        func_node = node.child_by_field_name("function")
        if func_node:
            text = _get_node_text(func_node, source)
            # Extract just the function name (last segment)
            name = text.split(".")[-1].strip()
            if name and name.isidentifier():
                result.append(text)
    for child in node.children:
        _walk_calls(child, source, result)


class PythonParser(BaseParser):
    def __init__(self):
        self._parser = _try_tree_sitter_python()

    def supported_languages(self) -> list[str]:
        return ["python"]

    def parse(self, path: Path) -> ParseResult:
        try:
            source_bytes = path.read_bytes()
            source_str = source_bytes.decode("utf-8", errors="replace")
        except OSError as e:
            return ParseResult(
                file_path=str(path),
                relative_path=path.name,
                language="python",
                line_count=0,
                parse_error=str(e),
            )

        lines = source_str.splitlines()
        line_count = len(lines)
        module_name = path.stem

        result = ParseResult(
            file_path=str(path),
            relative_path=path.name,
            language="python",
            line_count=line_count,
            raw_content=source_str,
            module_name=module_name,
        )

        if self._parser is None:
            # Fallback: regex-based extraction
            result = self._regex_parse(source_str, result)
        else:
            try:
                tree = self._parser.parse(source_bytes)
                self._ts_parse(tree.root_node, source_bytes, result)
            except Exception as e:
                logger.warning("Tree-sitter parse failed for %s: %s", path, e)
                result = self._regex_parse(source_str, result)

        return result

    def _ts_parse(self, root, source: bytes, result: ParseResult):
        for node in root.children:
            if node.type == "import_statement":
                self._extract_import(node, source, result)
            elif node.type == "import_from_statement":
                self._extract_import_from(node, source, result)
            elif node.type == "function_definition":
                fn = self._extract_function(node, source, result.file_path, None)
                if fn:
                    result.functions.append(fn)
            elif node.type == "decorated_definition":
                inner = node.child_by_field_name("definition")
                if inner and inner.type == "function_definition":
                    fn = self._extract_function(inner, source, result.file_path, None, node)
                    if fn:
                        result.functions.append(fn)
                elif inner and inner.type == "class_definition":
                    cls = self._extract_class(inner, source, result.file_path, node)
                    if cls:
                        result.classes.append(cls)
            elif node.type == "class_definition":
                cls = self._extract_class(node, source, result.file_path)
                if cls:
                    result.classes.append(cls)

    def _extract_import(self, node, source: bytes, result: ParseResult):
        names = []
        for child in node.children:
            if child.type == "dotted_name":
                names.append(_get_node_text(child, source))
            elif child.type == "aliased_import":
                name_node = child.child_by_field_name("name")
                alias_node = child.child_by_field_name("alias")
                if name_node:
                    names.append(_get_node_text(name_node, source))
        for name in names:
            result.imports.append(ImportInfo(module=name, line=node.start_point[0] + 1))

    def _extract_import_from(self, node, source: bytes, result: ParseResult):
        module = ""
        imported_names = []
        for child in node.children:
            if child.type == "dotted_name":
                module = _get_node_text(child, source)
            elif child.type == "relative_import":
                module = _get_node_text(child, source)
            elif child.type in ("import_prefix",):
                pass
            elif child.type == "identifier":
                imported_names.append(_get_node_text(child, source))
            elif child.type == "aliased_import":
                name_node = child.child_by_field_name("name")
                if name_node:
                    imported_names.append(_get_node_text(name_node, source))
        result.imports.append(ImportInfo(
            module=module,
            imported_names=imported_names,
            is_relative=module.startswith("."),
            line=node.start_point[0] + 1,
        ))

    def _extract_function(
        self, node, source: bytes, file_path: str,
        parent_class: Optional[str], decorated_node=None
    ) -> Optional[FunctionInfo]:
        name_node = node.child_by_field_name("name")
        if not name_node:
            return None
        name = _get_node_text(name_node, source)
        qualified = f"{parent_class}.{name}" if parent_class else name

        params_node = node.child_by_field_name("parameters")
        params = _extract_parameters(params_node, source) if params_node else []

        return_node = node.child_by_field_name("return_type")
        return_type = _get_node_text(return_node, source) if return_node else None

        decorators = _extract_decorators(decorated_node or node, source)
        docstring = _get_docstring(node, source)
        calls = _extract_calls_from_body(node, source)

        is_async = any(c.type == "async" for c in node.children)

        sig_parts = [name, "(", ", ".join(params), ")"]
        if return_type:
            sig_parts += [" -> ", return_type]
        signature = "".join(sig_parts)

        body = _get_node_text(node, source)

        return FunctionInfo(
            name=name,
            qualified_name=qualified,
            file_path=file_path,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            signature=signature,
            docstring=docstring,
            is_async=is_async,
            is_method=parent_class is not None,
            decorators=decorators,
            parameters=params,
            return_type=return_type,
            parent_class=parent_class,
            calls=calls,
            body=body,
        )

    def _extract_class(self, node, source: bytes, file_path: str, decorated_node=None) -> Optional[ClassInfo]:
        name_node = node.child_by_field_name("name")
        if not name_node:
            return None
        name = _get_node_text(name_node, source)

        bases = []
        args_node = node.child_by_field_name("superclasses")
        if args_node:
            for child in args_node.children:
                if child.type in ("identifier", "attribute"):
                    bases.append(_get_node_text(child, source))

        decorators = _extract_decorators(decorated_node or node, source)
        is_abstract = any("ABC" in d or "abstract" in d.lower() for d in decorators + bases)
        docstring = _get_docstring(node, source)
        body = _get_node_text(node, source)

        cls = ClassInfo(
            name=name,
            qualified_name=name,
            file_path=file_path,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            docstring=docstring,
            is_abstract=is_abstract,
            decorators=decorators,
            bases=bases,
            body=body,
        )

        # Extract methods
        body_node = node.child_by_field_name("body")
        if body_node:
            for child in body_node.children:
                if child.type == "function_definition":
                    fn = self._extract_function(child, source, file_path, name)
                    if fn:
                        cls.methods.append(fn)
                elif child.type == "decorated_definition":
                    inner = child.child_by_field_name("definition")
                    if inner and inner.type == "function_definition":
                        fn = self._extract_function(inner, source, file_path, name, child)
                        if fn:
                            cls.methods.append(fn)

        return cls

    def _regex_parse(self, source: str, result: ParseResult) -> ParseResult:
        """Fallback regex-based parser when tree-sitter is unavailable."""
        lines = source.splitlines()
        i = 0
        while i < len(lines):
            line = lines[i]
            # Imports
            m = re.match(r"^import\s+([\w., ]+)", line)
            if m:
                for mod in m.group(1).split(","):
                    result.imports.append(ImportInfo(module=mod.strip(), line=i + 1))
            m = re.match(r"^from\s+([\w.]+)\s+import\s+(.+)", line)
            if m:
                names = [n.strip() for n in m.group(2).split(",")]
                result.imports.append(ImportInfo(
                    module=m.group(1), imported_names=names, line=i + 1
                ))
            # Functions
            m = re.match(r"^(async\s+)?def\s+(\w+)\s*\(([^)]*)\)", line)
            if m:
                name = m.group(2)
                params = [p.strip() for p in m.group(3).split(",") if p.strip()]
                result.functions.append(FunctionInfo(
                    name=name, qualified_name=name,
                    file_path=result.file_path,
                    start_line=i + 1, end_line=i + 1,
                    parameters=params,
                    is_async=bool(m.group(1)),
                ))
            # Classes
            m = re.match(r"^class\s+(\w+)\s*(?:\(([^)]*)\))?", line)
            if m:
                name = m.group(1)
                bases_str = m.group(2) or ""
                bases = [b.strip() for b in bases_str.split(",") if b.strip()]
                result.classes.append(ClassInfo(
                    name=name, qualified_name=name,
                    file_path=result.file_path,
                    start_line=i + 1, end_line=i + 1,
                    bases=bases,
                ))
            i += 1
        return result
