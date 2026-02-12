from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ImportInfo:
    module: str
    alias: Optional[str] = None
    imported_names: list[str] = field(default_factory=list)
    is_relative: bool = False
    line: int = 0


@dataclass
class FunctionInfo:
    name: str
    qualified_name: str
    file_path: str
    start_line: int
    end_line: int
    signature: str = ""
    docstring: Optional[str] = None
    is_async: bool = False
    is_method: bool = False
    decorators: list[str] = field(default_factory=list)
    parameters: list[str] = field(default_factory=list)
    return_type: Optional[str] = None
    parent_class: Optional[str] = None
    calls: list[str] = field(default_factory=list)
    body: str = ""


@dataclass
class ClassInfo:
    name: str
    qualified_name: str
    file_path: str
    start_line: int
    end_line: int
    docstring: Optional[str] = None
    is_abstract: bool = False
    decorators: list[str] = field(default_factory=list)
    bases: list[str] = field(default_factory=list)
    methods: list[FunctionInfo] = field(default_factory=list)
    body: str = ""


@dataclass
class InterfaceInfo:
    name: str
    qualified_name: str
    file_path: str
    start_line: int
    end_line: int
    methods: list[str] = field(default_factory=list)
    body: str = ""


@dataclass
class CodeChunk:
    chunk_id: str
    content: str
    file_path: str
    start_line: int
    end_line: int
    chunk_type: str  # "function" | "class" | "module" | "text"
    language: str = ""
    entity_name: Optional[str] = None
    parent_class: Optional[str] = None
    decorators: list[str] = field(default_factory=list)
    codebase_id: str = ""
    metadata: dict = field(default_factory=dict)


@dataclass
class ParseResult:
    file_path: str
    relative_path: str
    language: str
    line_count: int
    functions: list[FunctionInfo] = field(default_factory=list)
    classes: list[ClassInfo] = field(default_factory=list)
    imports: list[ImportInfo] = field(default_factory=list)
    interfaces: list[InterfaceInfo] = field(default_factory=list)
    raw_content: str = ""
    module_name: Optional[str] = None
    parse_error: Optional[str] = None
