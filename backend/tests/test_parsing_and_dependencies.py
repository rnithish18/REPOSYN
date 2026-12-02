"""Phase 3 tests: Python AST parser, Tree-sitter JS parser, NetworkX dependency graph, and API."""

from __future__ import annotations

import base64
from typing import Any, Dict

from fastapi.testclient import TestClient
import httpx
import pytest

from app.ingestion.github import GitHubClient
from app.parsing.dependency_graph import build_dependency_graph
from app.parsing.javascript_parser import parse_javascript_source
from app.parsing.python_parser import parse_python_source


def test_python_ast_parser_and_syntax_error_handling() -> None:
    src = '''"""User service."""
from app.models import User
import os

class AuthService:
    """Handles login."""

    async def authenticate(self, email: str, password: str) -> bool:
        if not email or not password:
            return False
        for attempt in range(3):
            if attempt == 2:
                return True
        return False

def helper(x: int) -> int:
    return x + 1
'''
    parsed = parse_python_source(src, "app/services/auth.py")
    assert parsed["module_docstring"] == "User service."
    assert len(parsed["classes"]) == 1
    assert parsed["classes"][0]["name"] == "AuthService"
    assert len(parsed["classes"][0]["methods"]) == 1
    method = parsed["classes"][0]["methods"][0]
    assert method["name"] == "authenticate"
    assert method["is_async"] is True
    assert method["complexity"] >= 4
    assert parsed["functions"][0]["name"] == "helper"
    assert [i["module"] for i in parsed["imports"]] == ["app.models", "os"]
    assert parsed["warnings"] == []

    bad = parse_python_source("def broken(:\n    pass\n", "bad.py")
    assert len(bad["warnings"]) == 1
    assert bad["warnings"][0]["type"] == "syntax_error"
    assert bad["warnings"][0]["line"] == 1


def test_javascript_tree_sitter_parser_and_syntax_error_handling() -> None:
    src = """import axios from "axios";
import { helper } from "./utils";
const fs = require("fs");

export class ApiClient {
  constructor(base) {
    this.base = base;
  }
  async fetchItems(id) {
    if (!id) {
      return [];
    }
    return [id];
  }
}

export function runTask(x) {
  return x > 0 ? x : 0;
}

const arrowFn = (a, b) => a + b;
"""
    parsed = parse_javascript_source(src, "web/client.js")
    assert [i["module"] for i in parsed["imports"]] == ["axios", "./utils", "fs"]
    assert parsed["classes"][0]["name"] == "ApiClient"
    assert [m["name"] for m in parsed["classes"][0]["methods"]] == ["constructor", "fetchItems"]
    fn_names = [f["name"] for f in parsed["functions"]]
    assert "runTask" in fn_names
    assert "arrowFn" in fn_names
    assert parsed["warnings"] == []

    broken = parse_javascript_source("function oops( { return ;", "web/broken.js")
    assert len(broken["warnings"]) >= 1
    assert broken["warnings"][0]["type"] == "syntax_error"


def test_dependency_graph_resolution_and_cycle_detection() -> None:
    a_py = parse_python_source("from .b import func_b\nimport requests\n", "pkg/a.py")
    b_py = parse_python_source("from .a import func_a\n", "pkg/b.py")
    c_js = parse_javascript_source("import { x } from './d';\nimport react from 'react';\n", "web/c.js")
    d_js = parse_javascript_source("export const x = 1;\n", "web/d.js")

    graph = build_dependency_graph(
        [
            ("pkg/a.py", "python", a_py),
            ("pkg/b.py", "python", b_py),
            ("web/c.js", "javascript", c_js),
            ("web/d.js", "javascript", d_js),
        ]
    )
    assert graph["metrics"]["internal_file_count"] == 4
    assert graph["metrics"]["internal_edge_count"] == 3
    assert graph["metrics"]["cycle_count"] == 1
    assert set(graph["cycles"][0]) == {"pkg/a.py", "pkg/b.py"}

    cycle_edges = [e for e in graph["edges"] if e["is_cycle"]]
    assert len(cycle_edges) == 2
    ext_names = [p["name"] for p in graph["external_packages"]]
    assert "requests" in ext_names
    assert "react" in ext_names


def test_dependencies_and_symbols_api_after_indexing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {
        "sha_main": "from app.utils import greet\n\ndef main():\n    return greet('REPOSYN')\n",
        "sha_utils": "def greet(name: str) -> str:\n    return f'Hello {name}'\n",
        "sha_web": "import { fmt } from './fmt';\nexport function render() { return fmt(); }\n",
        "sha_fmt": "export const fmt = () => 'ok';\n",
    }

    async def fake_request(self: GitHubClient, method: str, path: str, **kwargs: Any) -> httpx.Response:
        req = httpx.Request(method, f"https://api.github.com{path}")
        if path == "/repos/octocat/parsed-repo":
            return httpx.Response(
                200,
                request=req,
                json={
                    "name": "parsed-repo",
                    "owner": {"login": "octocat"},
                    "html_url": "https://github.com/octocat/parsed-repo",
                    "default_branch": "main",
                },
            )
        if path == "/repos/octocat/parsed-repo/branches":
            return httpx.Response(200, request=req, json=[{"name": "main"}])
        if path == "/repos/octocat/parsed-repo/branches/main":
            return httpx.Response(200, request=req, json={"name": "main", "commit": {"sha": "parsedsha"}})
        if path.startswith("/repos/octocat/parsed-repo/git/trees/"):
            return httpx.Response(
                200,
                request=req,
                json={
                    "truncated": False,
                    "tree": [
                        {"path": "app/main.py", "type": "blob", "sha": "sha_main", "size": 70},
                        {"path": "app/utils.py", "type": "blob", "sha": "sha_utils", "size": 60},
                        {"path": "web/index.js", "type": "blob", "sha": "sha_web", "size": 65},
                        {"path": "web/fmt.js", "type": "blob", "sha": "sha_fmt", "size": 30},
                    ],
                },
            )
        if path.startswith("/repos/octocat/parsed-repo/git/blobs/"):
            sha = path.rsplit("/", 1)[-1]
            encoded = base64.b64encode(files[sha].encode("utf-8")).decode("ascii")
            return httpx.Response(200, request=req, json={"encoding": "base64", "content": encoded})
        return httpx.Response(404, request=req)

    monkeypatch.setattr(GitHubClient, "_request", fake_request)

    reg = client.post(
        "/api/v1/auth/register",
        json={"name": "Parser Tester", "email": "parser@example.com", "password": "StrongPassword123!"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    repo = client.post(
        "/api/v1/repositories/connect",
        headers=headers,
        json={"repository_url": "https://github.com/octocat/parsed-repo"},
    ).json()
    repo_id = repo["id"]

    assert client.post(f"/api/v1/repositories/{repo_id}/index", headers=headers).status_code == 202

    deps_resp = client.get(f"/api/v1/repositories/{repo_id}/dependencies", headers=headers)
    assert deps_resp.status_code == 200
    deps = deps_resp.json()
    assert deps["metrics"]["internal_file_count"] == 4
    assert deps["metrics"]["internal_edge_count"] == 2
    edge_pairs = {(e["source_file"], e["target_file"]) for e in deps["edges"]}
    assert ("app/main.py", "app/utils.py") in edge_pairs
    assert ("web/index.js", "web/fmt.js") in edge_pairs

    sym_resp = client.get(
        f"/api/v1/repositories/{repo_id}/symbols", headers=headers, params={"q": "greet"}
    )
    assert sym_resp.status_code == 200
    assert sym_resp.json()["total"] == 1
    assert sym_resp.json()["items"][0]["file_path"] == "app/utils.py"
