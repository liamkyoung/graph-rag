"""Unit tests for C#, JSON, and Markdown parsers."""
import textwrap
from pathlib import Path

import pytest

from src.ingestion.parsers.csharp_parser import CSharpParser
from src.ingestion.parsers.json_parser import JSONParser
from src.ingestion.parsers.markdown_parser import MarkdownParser
from src.ingestion.parsers.parser_registry import get_parser

# ── Fixtures ─────────────────────────────────────────────────────────────────

CSHARP_SRC = textwrap.dedent("""\
    using System;
    using System.Threading.Tasks;
    using Microsoft.AspNetCore.Mvc;

    namespace MyApp.Controllers
    {
        /// <summary>Handles authentication endpoints.</summary>
        [ApiController]
        [Route("api/[controller]")]
        public class AuthController : ControllerBase
        {
            private readonly IAuthService _authService;

            public AuthController(IAuthService authService)
            {
                _authService = authService;
            }

            [HttpPost("login")]
            public async Task<IActionResult> Login([FromBody] LoginRequest request)
            {
                var token = await _authService.LoginAsync(request.Username, request.Password);
                if (token == null) return Unauthorized();
                return Ok(new { token });
            }

            private string HashPassword(string password)
            {
                return BCrypt.HashPassword(password);
            }
        }

        public interface IAuthService
        {
            Task<string?> LoginAsync(string username, string password);
            void Logout(string token);
        }
    }
""")

JSON_SRC = textwrap.dedent("""\
    {
      "name": "my-next-app",
      "version": "1.0.0",
      "scripts": {
        "dev": "next dev",
        "build": "next build"
      },
      "dependencies": {
        "next": "^14.0.0",
        "react": "^18.0.0",
        "react-dom": "^18.0.0"
      },
      "devDependencies": {
        "typescript": "^5.0.0",
        "@types/react": "^18.0.0"
      }
    }
""")

MARKDOWN_SRC = textwrap.dedent("""\
    # My Next.js App

    A simple full-stack web application.

    ## Authentication

    Uses JWT tokens for stateless auth. Call `/api/auth/login` with username
    and password to receive a bearer token.

    ### Login Flow

    1. POST credentials to `/api/auth/login`
    2. Receive JWT token
    3. Include `Authorization: Bearer <token>` on subsequent requests

    ## API Reference

    All endpoints require authentication unless marked as public.

    ### GET /api/posts

    Returns paginated list of posts.
""")


@pytest.fixture
def tmp_cs_file(tmp_path):
    p = tmp_path / "AuthController.cs"
    p.write_text(CSHARP_SRC, encoding="utf-8")
    return p


@pytest.fixture
def tmp_json_file(tmp_path):
    p = tmp_path / "package.json"
    p.write_text(JSON_SRC, encoding="utf-8")
    return p


@pytest.fixture
def tmp_md_file(tmp_path):
    p = tmp_path / "README.md"
    p.write_text(MARKDOWN_SRC, encoding="utf-8")
    return p


# ── C# tests ─────────────────────────────────────────────────────────────────

def test_csharp_parser_classes(tmp_cs_file):
    result = CSharpParser().parse(tmp_cs_file)
    assert result.language == "csharp"
    assert result.parse_error is None
    class_names = [c.name for c in result.classes]
    assert "AuthController" in class_names


def test_csharp_parser_methods(tmp_cs_file):
    result = CSharpParser().parse(tmp_cs_file)
    auth_cls = next(c for c in result.classes if c.name == "AuthController")
    method_names = [m.name for m in auth_cls.methods]
    assert "Login" in method_names
    assert "HashPassword" in method_names


def test_csharp_parser_constructor(tmp_cs_file):
    result = CSharpParser().parse(tmp_cs_file)
    auth_cls = next(c for c in result.classes if c.name == "AuthController")
    has_ctor = any("ctor" in m.name for m in auth_cls.methods)
    assert has_ctor


def test_csharp_parser_async_method(tmp_cs_file):
    result = CSharpParser().parse(tmp_cs_file)
    auth_cls = next(c for c in result.classes if c.name == "AuthController")
    login = next(m for m in auth_cls.methods if m.name == "Login")
    assert login.is_async


def test_csharp_parser_attributes(tmp_cs_file):
    result = CSharpParser().parse(tmp_cs_file)
    auth_cls = next(c for c in result.classes if c.name == "AuthController")
    assert any("ApiController" in d for d in auth_cls.decorators)


def test_csharp_parser_interface(tmp_cs_file):
    result = CSharpParser().parse(tmp_cs_file)
    iface_names = [i.name for i in result.interfaces]
    assert "IAuthService" in iface_names
    iface = next(i for i in result.interfaces if i.name == "IAuthService")
    assert "LoginAsync" in iface.methods


def test_csharp_parser_usings(tmp_cs_file):
    result = CSharpParser().parse(tmp_cs_file)
    modules = [i.module for i in result.imports]
    assert any("System" in m for m in modules)
    assert any("AspNetCore" in m for m in modules)


def test_csharp_parser_bases(tmp_cs_file):
    result = CSharpParser().parse(tmp_cs_file)
    auth_cls = next(c for c in result.classes if c.name == "AuthController")
    assert "ControllerBase" in auth_cls.bases


def test_csharp_registry():
    parser = get_parser("csharp")
    assert "csharp" in parser.supported_languages()


# ── JSON tests ────────────────────────────────────────────────────────────────

def test_json_parser_dependencies(tmp_json_file):
    result = JSONParser().parse(tmp_json_file)
    assert result.language == "json"
    assert result.parse_error is None
    dep_modules = [i.module for i in result.imports]
    assert "next" in dep_modules
    assert "react" in dep_modules
    assert "typescript" in dep_modules


def test_json_parser_versions(tmp_json_file):
    result = JSONParser().parse(tmp_json_file)
    next_dep = next(i for i in result.imports if i.module == "next")
    assert next_dep.alias == "^14.0.0"


def test_json_parser_raw_content(tmp_json_file):
    result = JSONParser().parse(tmp_json_file)
    assert "my-next-app" in result.raw_content


def test_json_registry():
    parser = get_parser("json")
    assert "json" in parser.supported_languages()


# ── Markdown tests ────────────────────────────────────────────────────────────

def test_markdown_parser_sections(tmp_md_file):
    result = MarkdownParser().parse(tmp_md_file)
    assert result.language == "markdown"
    assert result.parse_error is None
    section_names = [f.name for f in result.functions]
    assert "Authentication" in section_names
    assert "API Reference" in section_names


def test_markdown_parser_nested_sections(tmp_md_file):
    result = MarkdownParser().parse(tmp_md_file)
    section_names = [f.name for f in result.functions]
    assert "Login Flow" in section_names
    assert "GET /api/posts" in section_names


def test_markdown_parser_section_body(tmp_md_file):
    result = MarkdownParser().parse(tmp_md_file)
    auth_section = next(f for f in result.functions if f.name == "Authentication")
    assert "JWT" in auth_section.body
    assert "bearer" in auth_section.body.lower()


def test_markdown_parser_line_numbers(tmp_md_file):
    result = MarkdownParser().parse(tmp_md_file)
    # Sections should have meaningful line numbers
    for section in result.functions:
        assert section.start_line >= 1
        assert section.end_line >= section.start_line


def test_markdown_registry():
    parser = get_parser("markdown")
    assert "markdown" in parser.supported_languages()
