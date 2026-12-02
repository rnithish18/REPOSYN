"""Phase 2 tests: GitHub URL validation, file filtering, path traversal, and repository API."""

from __future__ import annotations

import base64
from typing import Any, Dict

from fastapi.testclient import TestClient
import httpx
import pytest

from app.ingestion.file_filter import (
    build_gitignore_spec,
    evaluate_file_inclusion,
    filter_repository_tree,
    sanitize_repo_path,
)
from app.ingestion.github import (
    GitHubClient,
    GitHubIntegrationError,
    validate_branch_name,
    validate_github_url,
)


def _register_and_headers(client: TestClient, email: str) -> Dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"name": "Repo User", "email": email, "password": "StrongPassword123!"},
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_github_url_and_branch_validation() -> None:
    parsed = validate_github_url("https://github.com/pallets/flask.git/")
    assert parsed.owner == "pallets"
    assert parsed.name == "flask"
    assert parsed.canonical_url == "https://github.com/pallets/flask"

    for bad_url in [
        "",
        "http://github.com/a/b",
        "https://gitlab.com/a/b",
        "https://127.0.0.1/a/b",
        "https://user:pass@github.com/a/b",
        "https://github.com/onlyowner",
        "https://github.com/a/b?token=1",
    ]:
        with pytest.raises(GitHubIntegrationError):
            validate_github_url(bad_url)

    assert validate_branch_name("feature/auth-v2") == "feature/auth-v2"
    for bad_branch in ["", "../main", "-flag", "feat..bar", "has space"]:
        with pytest.raises(GitHubIntegrationError):
            validate_branch_name(bad_branch)


def test_path_traversal_and_file_filtering() -> None:
    assert sanitize_repo_path("src\\app\\main.py") == "src/app/main.py"
    for bad_path in ["../secret.txt", "/etc/passwd", "a/../b.py", "bad\x00.py", ""]:
        with pytest.raises(ValueError):
            sanitize_repo_path(bad_path)

    gi = build_gitignore_spec(["*.generated.py\nignored_folder/\n"])
    assert evaluate_file_inclusion(".env", 100, max_file_size_bytes=5000).reason == "secret_file"
    assert evaluate_file_inclusion(".env.production", 100, max_file_size_bytes=5000).reason == "secret_file"
    assert evaluate_file_inclusion("keys/server.pem", 100, max_file_size_bytes=5000).reason == "secret_file"
    assert evaluate_file_inclusion(".env.example", 100, max_file_size_bytes=5000).included is True
    assert evaluate_file_inclusion("node_modules/pkg/index.js", 100, max_file_size_bytes=5000).reason == "ignored_directory"
    assert evaluate_file_inclusion("assets/logo.png", 100, max_file_size_bytes=5000).reason == "binary_or_lock_file"
    assert evaluate_file_inclusion("package-lock.json", 100, max_file_size_bytes=5000).reason == "binary_or_lock_file"
    assert evaluate_file_inclusion("src/out.generated.py", 100, max_file_size_bytes=5000, gitignore_spec=gi).reason == "gitignore"
    assert evaluate_file_inclusion("big.py", 9000, max_file_size_bytes=5000).reason == "oversized_file"
    assert evaluate_file_inclusion("notes.xyz", 100, max_file_size_bytes=5000).reason == "unsupported_extension"

    selected, summary = filter_repository_tree(
        [
            ("README.md", 100),
            ("app/main.py", 200),
            ("web/index.js", 150),
            (".env", 50),
            ("docs.md", 300),
        ],
        max_files=2,
        max_file_size_bytes=1000,
        max_total_bytes=10000,
    )
    selected_paths = [item[0] for item in selected]
    # Code files prioritized over markdown when hitting file limit
    assert selected_paths == ["app/main.py", "web/index.js"]
    assert summary.skipped_counts["secret_file"] == 1
    assert summary.skipped_counts["file_count_limit"] == 2


def test_connect_index_files_and_ownership(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sample_files = {
        "sha_gi": ".venv/\n*.log\n",
        "sha_py": "def add(a: int, b: int) -> int:\n    return a + b\n",
        "sha_js": "export function greet(name) { return `hi ${name}`; }\n",
        "sha_env": "SECRET_KEY=should_never_be_indexed\n",
    }

    async def fake_request(self: GitHubClient, method: str, path: str, **kwargs: Any) -> httpx.Response:
        req = httpx.Request(method, f"https://api.github.com{path}")
        if path == "/repos/octocat/sample-app":
            return httpx.Response(
                200,
                request=req,
                json={
                    "name": "sample-app",
                    "owner": {"login": "octocat"},
                    "html_url": "https://github.com/octocat/sample-app",
                    "default_branch": "main",
                    "description": "Sample test repo",
                    "private": False,
                },
            )
        if path == "/repos/octocat/sample-app/branches":
            return httpx.Response(
                200,
                request=req,
                json=[{"name": "main"}, {"name": "dev"}],
            )
        if path == "/repos/octocat/sample-app/branches/main":
            return httpx.Response(
                200, request=req, json={"name": "main", "commit": {"sha": "abc123main"}}
            )
        if path == "/repos/octocat/sample-app/branches/dev":
            return httpx.Response(
                200, request=req, json={"name": "dev", "commit": {"sha": "def456dev"}}
            )
        if path.startswith("/repos/octocat/sample-app/git/trees/"):
            return httpx.Response(
                200,
                request=req,
                json={
                    "truncated": False,
                    "tree": [
                        {"path": ".gitignore", "type": "blob", "sha": "sha_gi", "size": 12},
                        {"path": "src/calc.py", "type": "blob", "sha": "sha_py", "size": 48},
                        {"path": "web/greet.js", "type": "blob", "sha": "sha_js", "size": 52},
                        {"path": ".env", "type": "blob", "sha": "sha_env", "size": 34},
                    ],
                },
            )
        if path.startswith("/repos/octocat/sample-app/git/blobs/"):
            sha = path.rsplit("/", 1)[-1]
            raw = sample_files[sha].encode("utf-8")
            encoded = base64.b64encode(raw).decode("ascii")
            return httpx.Response(200, request=req, json={"encoding": "base64", "content": encoded})
        return httpx.Response(404, request=req, json={"message": "Not Found"})

    monkeypatch.setattr(GitHubClient, "_request", fake_request)

    owner_headers = _register_and_headers(client, "owner@example.com")
    other_headers = _register_and_headers(client, "other@example.com")

    # Reject invalid URL via API
    bad_connect = client.post(
        "/api/v1/repositories/connect",
        headers=owner_headers,
        json={"repository_url": "https://evil.example.com/a/b"},
    )
    assert bad_connect.status_code == 400

    # Connect valid repository
    conn_resp = client.post(
        "/api/v1/repositories/connect",
        headers=owner_headers,
        json={"repository_url": "https://github.com/octocat/sample-app"},
    )
    assert conn_resp.status_code == 201
    repo = conn_resp.json()
    repo_id = repo["id"]
    assert repo["branch"] == "main"
    assert "dev" in repo["available_branches"]

    # Index repository (202 Accepted, BackgroundTasks runs in TestClient)
    idx_resp = client.post(f"/api/v1/repositories/{repo_id}/index", headers=owner_headers)
    assert idx_resp.status_code == 202
    assert idx_resp.json()["status"] == "indexing"

    # Check updated repo status & ingestion summary
    detail = client.get(f"/api/v1/repositories/{repo_id}", headers=owner_headers)
    assert detail.status_code == 200
    detail_json = detail.json()
    assert detail_json["indexing_status"] == "indexed"
    assert detail_json["file_count"] == 3
    assert detail_json["skipped_file_count"] == 1

    # List files
    files_resp = client.get(f"/api/v1/repositories/{repo_id}/files", headers=owner_headers)
    assert files_resp.status_code == 200
    paths = [f["file_path"] for f in files_resp.json()["items"]]
    assert "src/calc.py" in paths
    assert "web/greet.js" in paths
    assert ".env" not in paths

    # Read file content
    content_resp = client.get(
        f"/api/v1/repositories/{repo_id}/files/content",
        headers=owner_headers,
        params={"path": "src/calc.py"},
    )
    assert content_resp.status_code == 200
    assert "def add" in content_resp.json()["content"]

    # Block path traversal on file content endpoint
    trav_resp = client.get(
        f"/api/v1/repositories/{repo_id}/files/content",
        headers=owner_headers,
        params={"path": "../../etc/passwd"},
    )
    assert trav_resp.status_code == 400

    # Other user must get 403 Forbidden
    forbidden = client.get(f"/api/v1/repositories/{repo_id}", headers=other_headers)
    assert forbidden.status_code == 403

    # Switch branch
    switch_resp = client.patch(
        f"/api/v1/repositories/{repo_id}/branch",
        headers=owner_headers,
        json={"branch": "dev"},
    )
    assert switch_resp.status_code == 200
    assert switch_resp.json()["branch"] == "dev"
    assert switch_resp.json()["commit_sha"] == "def456dev"


def test_empty_github_repo_indexes_cleanly(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def empty_request(self: GitHubClient, method: str, path: str, **kwargs: Any) -> httpx.Response:
        req = httpx.Request(method, f"https://api.github.com{path}")
        if path == "/repos/octocat/empty-repo":
            return httpx.Response(
                200,
                request=req,
                json={
                    "name": "empty-repo",
                    "owner": {"login": "octocat"},
                    "html_url": "https://github.com/octocat/empty-repo",
                    "default_branch": "main",
                },
            )
        if path == "/repos/octocat/empty-repo/branches":
            return httpx.Response(200, request=req, json=[{"name": "main"}])
        if path == "/repos/octocat/empty-repo/branches/main":
            return httpx.Response(200, request=req, json={"name": "main", "commit": {"sha": "emptysha"}})
        if path.startswith("/repos/octocat/empty-repo/git/trees/"):
            return httpx.Response(200, request=req, json={"truncated": False, "tree": []})
        return httpx.Response(404, request=req)

    monkeypatch.setattr(GitHubClient, "_request", empty_request)
    headers = _register_and_headers(client, "empty@example.com")
    conn = client.post(
        "/api/v1/repositories/connect",
        headers=headers,
        json={"repository_url": "https://github.com/octocat/empty-repo"},
    )
    assert conn.status_code == 201
    repo_id = conn.json()["id"]
    idx = client.post(f"/api/v1/repositories/{repo_id}/index", headers=headers)
    assert idx.status_code == 202
    detail = client.get(f"/api/v1/repositories/{repo_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["indexing_status"] == "indexed"
    assert detail.json()["file_count"] == 0
