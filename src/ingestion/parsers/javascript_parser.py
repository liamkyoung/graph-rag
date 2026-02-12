"""Tree-sitter based JavaScript/TypeScript parser."""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Optional

from ..models import ClassInfo, FunctionInfo, ImportInfo, InterfaceInfo, ParseResult
from .base_parser import BaseParser

logger = logging.getLogger(__name__)


def _try_ts_parser(lang: str):
    try:
        import tree_sitter_languages
        return tree_sitter_languages.get_parser(lang)
    except Exception:
        return None


def _get_node_text(node, source: bytes) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


class JavaScriptParser(BaseParser):
    def __init__(self):
        self._js_parser = _try_ts_parser("javascript")
        self._ts_parser = _try_ts_parser("typescript")

    def supported_languages(self) -> list[str]:
        return ["javascript", "typescript"]

    def parse(self, path: Path) -> ParseResult:
        try:
            source_bytes = path.read_bytes()
            source_str = source_bytes.decode("utf-8", errors="replace")
        except OSError as e:
            return ParseResult(
                file_path=str(path), relative_path=path.name,
                language="javascript", line_count=0, parse_error=str(e),
            )

        suffix = path.suffix.lower()
        language = "typescript" if suffix in (".ts", ".tsx") else "javascript"
        line_count = len(source_str.splitlines())

        result = ParseResult(
            file_path=str(path), relative_path=path.name,
            language=language, line_count=line_count,
            raw_content=source_str, module_name=path.stem,
        )

        parser = self._ts_parser if language == "typescript" else self._js_parser
        if parser is None:
            result = self._regex_parse(source_str, result)
        else:
            try:
                tree = parser.parse(source_bytes)
                self._ts_walk(tree.root_node, source_bytes, result)
            except Exception as e:
                logger.warning("Tree-sitter JS/TS parse failed for %s: %s", path, e)
                result = self._regex_parse(source_str, result)
        return result

    def _ts_walk(self, root, source: bytes, result: ParseResult):
        for node in root.children:
            ntype = node.type
            if ntype in ("import_statement", "import_declaration"):
                self._extract_import(node, source, result)
            elif ntype in ("function_declaration", "generator_function_declaration"):
                fn = self._extract_function(node, source, result.file_path)
                if fn:
                    result.functions.append(fn)
            elif ntype == "lexical_declaration":
                # const foo = function / arrow
                for child in node.children:
                    if child.type == "variable_declarator":
                        val = child.child_by_field_name("value")
                        if val and val.type in ("arrow_function", "function", "function_expression"):
                            fn = self._extract_function(val, source, result.file_path, child)
                            if fn:
                                result.functions.append(fn)
            elif ntype == "class_declaration":
                cls = self._extract_class(node, source, result.file_path)
                if cls:
                    result.classes.append(cls)
            elif ntype in ("interface_declaration",):
                iface = self._extract_interface(node, source, result.file_path)
                if iface:
                    result.interfaces.append(iface)
            elif ntype == "export_statement":
                for child in node.children:
                    if child.type == "function_declaration":
                        fn = self._extract_function(child, source, result.file_path)
                        if fn:
                            result.functions.append(fn)
                    elif child.type == "class_declaration":
                        cls = self._extract_class(child, source, result.file_path)
                        if cls:
                            result.classes.append(cls)
                    elif child.type == "interface_declaration":
                        iface = self._extract_interface(child, source, result.file_path)
                        if iface:
                            result.interfaces.append(iface)

    def _extract_import(self, node, source: bytes, result: ParseResult):
        module = ""
        names = []
        for child in node.children:
            if child.type == "string":
                module = _get_node_text(child, source).strip("'\"")
            elif child.type == "import_clause":
                for ic in child.children:
                    if ic.type == "identifier":
                        names.append(_get_node_text(ic, source))
                    elif ic.type == "named_imports":
                        for ni in ic.children:
                            if ni.type == "import_specifier":
                                name_node = ni.child_by_field_name("name")
                                if name_node:
                                    names.append(_get_node_text(name_node, source))
        result.imports.append(ImportInfo(module=module, imported_names=names, line=node.start_point[0] + 1))

    def _extract_function(self, node, source: bytes, file_path: str, name_node_override=None) -> Optional[FunctionInfo]:
        name = ""
        name_node = node.child_by_field_name("name")
        if name_node:
            name = _get_node_text(name_node, source)
        elif name_node_override:
            nn = name_node_override.child_by_field_name("name")
            if nn:
                name = _get_node_text(nn, source)
        if not name:
            return None

        params = []
        params_node = node.child_by_field_name("parameters") or node.child_by_field_name("formal_parameters")
        if params_node:
            for child in params_node.children:
                if child.type in ("identifier", "required_parameter", "optional_parameter",
                                  "rest_parameter", "assignment_pattern"):
                    params.append(_get_node_text(child, source))

        is_async = any(c.type == "async" for c in node.children)
        body = _get_node_text(node, source)

        return FunctionInfo(
            name=name, qualified_name=name,
            file_path=file_path,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            signature=f"{name}({', '.join(params)})",
            is_async=is_async,
            parameters=params,
            body=body,
        )

    def _extract_class(self, node, source: bytes, file_path: str) -> Optional[ClassInfo]:
        name_node = node.child_by_field_name("name")
        if not name_node:
            return None
        name = _get_node_text(name_node, source)

        bases = []
        heritage_node = node.child_by_field_name("superclass")
        if heritage_node:
            bases.append(_get_node_text(heritage_node, source))

        body = _get_node_text(node, source)
        cls = ClassInfo(
            name=name, qualified_name=name,
            file_path=file_path,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            bases=bases, body=body,
        )

        body_node = node.child_by_field_name("body")
        if body_node:
            for child in body_node.children:
                if child.type == "method_definition":
                    fn = self._extract_method(child, source, file_path, name)
                    if fn:
                        cls.methods.append(fn)
        return cls

    def _extract_method(self, node, source: bytes, file_path: str, parent: str) -> Optional[FunctionInfo]:
        name_node = node.child_by_field_name("name")
        if not name_node:
            return None
        name = _get_node_text(name_node, source)
        params_node = node.child_by_field_name("parameters") or node.child_by_field_name("formal_parameters")
        params = []
        if params_node:
            for child in params_node.children:
                if child.type in ("identifier", "required_parameter"):
                    params.append(_get_node_text(child, source))

        is_async = any(c.type == "async" for c in node.children)
        body = _get_node_text(node, source)
        return FunctionInfo(
            name=name, qualified_name=f"{parent}.{name}",
            file_path=file_path,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            signature=f"{name}({', '.join(params)})",
            is_async=is_async, is_method=True,
            parameters=params, parent_class=parent,
            body=body,
        )

    def _extract_interface(self, node, source: bytes, file_path: str) -> Optional[InterfaceInfo]:
        name_node = node.child_by_field_name("name")
        if not name_node:
            return None
        name = _get_node_text(name_node, source)
        body = _get_node_text(node, source)
        methods = []
        body_node = node.child_by_field_name("body")
        if body_node:
            for child in body_node.children:
                if child.type in ("method_signature", "property_signature"):
                    n = child.child_by_field_name("name")
                    if n:
                        methods.append(_get_node_text(n, source))
        return InterfaceInfo(
            name=name, qualified_name=name,
            file_path=file_path,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            methods=methods, body=body,
        )

    def _regex_parse(self, source: str, result: ParseResult) -> ParseResult:
        for i, line in enumerate(source.splitlines(), 1):
            m = re.match(r"^import\s+.*from\s+['\"](.+)['\"]", line)
            if m:
                result.imports.append(ImportInfo(module=m.group(1), line=i))
            m = re.match(r"^(?:export\s+)?(?:async\s+)?function\s+(\w+)", line)
            if m:
                result.functions.append(FunctionInfo(
                    name=m.group(1), qualified_name=m.group(1),
                    file_path=result.file_path, start_line=i, end_line=i,
                ))
            m = re.match(r"^(?:export\s+)?class\s+(\w+)(?:\s+extends\s+(\w+))?", line)
            if m:
                bases = [m.group(2)] if m.group(2) else []
                result.classes.append(ClassInfo(
                    name=m.group(1), qualified_name=m.group(1),
                    file_path=result.file_path, start_line=i, end_line=i,
                    bases=bases,
                ))
        return result
