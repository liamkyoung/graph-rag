"""Tree-sitter based C# parser."""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Optional

from ..models import ClassInfo, FunctionInfo, ImportInfo, InterfaceInfo, ParseResult
from .base_parser import BaseParser

logger = logging.getLogger(__name__)


def _try_csharp_parser():
    try:
        import tree_sitter_languages
        return tree_sitter_languages.get_parser("c_sharp")
    except Exception:
        return None


def _get_text(node, source: bytes) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _get_field(node, field: str, source: bytes) -> Optional[str]:
    child = node.child_by_field_name(field)
    if child:
        return _get_text(child, source)
    return None


def _get_attributes(node, source: bytes) -> list[str]:
    """Extract C# attributes (equivalent to decorators)."""
    attrs = []
    for child in node.children:
        if child.type == "attribute_list":
            # Strip brackets
            raw = _get_text(child, source).strip("[]").strip()
            for attr in raw.split(","):
                attr = attr.strip()
                if attr:
                    attrs.append(attr)
    return attrs


def _is_async(node, source: bytes) -> bool:
    for child in node.children:
        if child.type == "modifier" and _get_text(child, source) == "async":
            return True
    return False


def _get_parameters(params_node, source: bytes) -> list[str]:
    if params_node is None:
        return []
    params = []
    for child in params_node.children:
        if child.type == "parameter":
            param_txt = _get_text(child, source)
            # Strip attributes like [FromBody]
            param_txt = re.sub(r"\[[^\]]+\]\s*", "", param_txt).strip()
            if param_txt:
                params.append(param_txt)
    return params


def _get_docstring(node, source: bytes) -> Optional[str]:
    """Extract XML doc comment (/// ...) before the node."""
    lines = source[:node.start_byte].decode("utf-8", errors="replace").splitlines()
    doc_lines = []
    for line in reversed(lines):
        stripped = line.strip()
        if stripped.startswith("///"):
            doc_lines.insert(0, stripped.lstrip("///").strip())
        elif stripped == "" and doc_lines:
            continue
        else:
            break
    if doc_lines:
        return " ".join(doc_lines)
    return None


class CSharpParser(BaseParser):
    def __init__(self):
        self._parser = _try_csharp_parser()

    def supported_languages(self) -> list[str]:
        return ["csharp"]

    def parse(self, path: Path) -> ParseResult:
        try:
            source_bytes = path.read_bytes()
            source_str = source_bytes.decode("utf-8", errors="replace")
        except OSError as e:
            return ParseResult(
                file_path=str(path), relative_path=path.name,
                language="csharp", line_count=0, parse_error=str(e),
            )

        line_count = len(source_str.splitlines())
        result = ParseResult(
            file_path=str(path), relative_path=path.name,
            language="csharp", line_count=line_count,
            raw_content=source_str, module_name=path.stem,
        )

        if self._parser is None:
            return self._regex_parse(source_str, result)

        try:
            tree = self._parser.parse(source_bytes)
            self._walk(tree.root_node, source_bytes, result)
        except Exception as e:
            logger.warning("C# tree-sitter parse error for %s: %s", path, e)
            return self._regex_parse(source_str, result)

        return result

    def _walk(self, node, source: bytes, result: ParseResult, namespace: str = ""):
        for child in node.children:
            ct = child.type
            if ct == "using_directive":
                self._extract_using(child, source, result)
            elif ct == "namespace_declaration":
                ns_name = _get_field(child, "name", source) or ""
                body = child.child_by_field_name("body")
                if body:
                    self._walk(body, source, result, namespace=ns_name)
                else:
                    self._walk(child, source, result, namespace=ns_name)
            elif ct == "file_scoped_namespace_declaration":
                ns_name = _get_field(child, "name", source) or ""
                self._walk(child, source, result, namespace=ns_name)
            elif ct == "class_declaration":
                cls = self._extract_class(child, source, result.file_path, namespace)
                if cls:
                    result.classes.append(cls)
            elif ct in ("struct_declaration", "record_declaration"):
                cls = self._extract_class(child, source, result.file_path, namespace)
                if cls:
                    result.classes.append(cls)
            elif ct == "interface_declaration":
                iface = self._extract_interface(child, source, result.file_path, namespace)
                if iface:
                    result.interfaces.append(iface)
            elif ct == "method_declaration":
                fn = self._extract_method(child, source, result.file_path, None)
                if fn:
                    result.functions.append(fn)
            else:
                # Recurse into declaration_list, etc.
                if child.child_count > 0:
                    self._walk(child, source, result, namespace)

    def _extract_using(self, node, source: bytes, result: ParseResult):
        # Skip `using static ...` and `using X = ...` aliased
        name_node = node.child_by_field_name("name")
        if not name_node:
            # Try finding first qualified_name / identifier child
            for c in node.children:
                if c.type in ("identifier", "qualified_name"):
                    name_node = c
                    break
        if name_node:
            module = _get_text(name_node, source)
            result.imports.append(ImportInfo(module=module, line=node.start_point[0] + 1))

    def _extract_class(
        self, node, source: bytes, file_path: str, namespace: str
    ) -> Optional[ClassInfo]:
        name_node = node.child_by_field_name("name")
        if not name_node:
            return None
        name = _get_text(name_node, source)
        qualified = f"{namespace}.{name}" if namespace else name

        # Base classes / interfaces
        bases = []
        base_node = node.child_by_field_name("bases")
        if base_node:
            for c in base_node.children:
                if c.type in ("identifier", "generic_name", "qualified_name"):
                    bases.append(_get_text(c, source))

        attrs = _get_attributes(node, source)
        is_abstract = any(
            c.type == "modifier" and _get_text(c, source) in ("abstract", "static")
            for c in node.children
        )
        docstring = _get_docstring(node, source)
        body = _get_text(node, source)

        cls = ClassInfo(
            name=name, qualified_name=qualified,
            file_path=file_path,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            docstring=docstring,
            is_abstract=is_abstract,
            decorators=attrs,
            bases=bases,
            body=body,
        )

        # Methods
        body_node = node.child_by_field_name("body")
        if body_node:
            for child in body_node.children:
                if child.type == "method_declaration":
                    fn = self._extract_method(child, source, file_path, qualified)
                    if fn:
                        cls.methods.append(fn)
                elif child.type == "constructor_declaration":
                    fn = self._extract_constructor(child, source, file_path, qualified)
                    if fn:
                        cls.methods.append(fn)

        return cls

    def _extract_method(
        self, node, source: bytes, file_path: str, parent_class: Optional[str]
    ) -> Optional[FunctionInfo]:
        name_node = node.child_by_field_name("name")
        if not name_node:
            return None
        name = _get_text(name_node, source)
        qualified = f"{parent_class}.{name}" if parent_class else name

        return_type = _get_field(node, "type", source)
        params_node = node.child_by_field_name("parameters")
        params = _get_parameters(params_node, source)
        attrs = _get_attributes(node, source)
        is_async_method = _is_async(node, source)
        docstring = _get_docstring(node, source)
        body = _get_text(node, source)

        # Signature
        sig = f"{name}({', '.join(params)})"
        if return_type:
            sig = f"{return_type} {sig}"

        # Extract calls (simple pattern: identifier followed by '(')
        body_node = node.child_by_field_name("body")
        calls = []
        if body_node:
            calls = _extract_calls(body_node, source)

        return FunctionInfo(
            name=name, qualified_name=qualified,
            file_path=file_path,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            signature=sig,
            docstring=docstring,
            is_async=is_async_method,
            is_method=parent_class is not None,
            decorators=attrs,
            parameters=params,
            return_type=return_type,
            parent_class=parent_class,
            calls=calls,
            body=body,
        )

    def _extract_constructor(
        self, node, source: bytes, file_path: str, parent_class: str
    ) -> Optional[FunctionInfo]:
        name_node = node.child_by_field_name("name")
        if not name_node:
            return None
        name = _get_text(name_node, source)
        params_node = node.child_by_field_name("parameters")
        params = _get_parameters(params_node, source)
        body = _get_text(node, source)
        return FunctionInfo(
            name=f"_ctor_{name}",
            qualified_name=f"{parent_class}..ctor",
            file_path=file_path,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            signature=f"{name}({', '.join(params)})",
            is_method=True,
            parameters=params,
            parent_class=parent_class,
            body=body,
        )

    def _extract_interface(
        self, node, source: bytes, file_path: str, namespace: str
    ) -> Optional[InterfaceInfo]:
        name_node = node.child_by_field_name("name")
        if not name_node:
            return None
        name = _get_text(name_node, source)
        qualified = f"{namespace}.{name}" if namespace else name
        body = _get_text(node, source)
        methods = []
        body_node = node.child_by_field_name("body")
        if body_node:
            for child in body_node.children:
                if child.type == "method_declaration":
                    n = child.child_by_field_name("name")
                    if n:
                        methods.append(_get_text(n, source))
        return InterfaceInfo(
            name=name, qualified_name=qualified,
            file_path=file_path,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
            methods=methods, body=body,
        )

    def _regex_parse(self, source: str, result: ParseResult) -> ParseResult:
        lines = source.splitlines()
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            # Using directives
            m = re.match(r"^using\s+([\w.]+);", stripped)
            if m:
                result.imports.append(ImportInfo(module=m.group(1), line=i))
            # Classes
            m = re.match(
                r"(?:public|private|internal|protected|abstract|sealed|static)?\s*"
                r"(?:partial\s+)?class\s+(\w+)(?:\s*:\s*([\w,\s<>]+))?",
                stripped,
            )
            if m:
                bases = [b.strip() for b in (m.group(2) or "").split(",") if b.strip()]
                result.classes.append(ClassInfo(
                    name=m.group(1), qualified_name=m.group(1),
                    file_path=result.file_path, start_line=i, end_line=i,
                    bases=bases,
                ))
            # Methods (simplified)
            m = re.match(
                r"(?:public|private|protected|internal|static|virtual|override|async)+"
                r"\s+[\w<>?\[\]]+\s+(\w+)\s*\(([^)]*)\)",
                stripped,
            )
            if m:
                params = [p.strip() for p in m.group(2).split(",") if p.strip()]
                result.functions.append(FunctionInfo(
                    name=m.group(1), qualified_name=m.group(1),
                    file_path=result.file_path, start_line=i, end_line=i,
                    parameters=params,
                ))
        return result


def _extract_calls(body_node, source: bytes) -> list[str]:
    """Walk body and collect invocation_expression call targets."""
    calls: list[str] = []
    _walk_calls(body_node, source, calls)
    return list(set(calls))


def _walk_calls(node, source: bytes, result: list[str]):
    if node.type == "invocation_expression":
        fn_node = node.child_by_field_name("function")
        if fn_node:
            txt = _get_text(fn_node, source)
            # Take last segment (method name)
            name = txt.split(".")[-1].strip()
            if name and re.match(r"^\w+$", name):
                result.append(txt)
    for child in node.children:
        _walk_calls(child, source, result)
