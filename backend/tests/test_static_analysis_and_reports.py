"""Phase 6 tests: Ruff, Bandit, detect-secrets scanners, secret redaction, review, test gen, and reports."""

from __future__ import annotations

import base64
from typing import Any, Dict

from fastapi.testclient import TestClient
import httpx
import pytest

from app.ingestion.github import GitHubClient
from app.services.test_validation import validate_generated_test_syntax


def _connect_and_index_vulnerable_repo(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, email: str
) -> tuple[Dict[str, str], str]:
    vulnerable_py = (
        "import os\n"
        "import subprocess\n"
        "import hashlib\n\n"
        "AWS_ACCESS_KEY = 'AKIAIOSFODNN7EXAMPLE'\n"
        "DB_PASS = 'SuperSecretPassValue987!'\n\n"
        "def run_cmd(cmd: str, cache={}):\n"
        "    unused_var = 42\n"
        "    digest = hashlib.md5(cmd.encode()).hexdigest()\n"
        "    return subprocess.run(cmd, shell=True), digest\n"
    )
    js_file = (
        "export function formatScore(val) {\n"
        "  if (val > 10) {\n"
        "    return val * 2;\n"
        "  }\n"
        "  return val;\n"
        "}\n"
    )
    blob_map = {"sha_vuln": vulnerable_py, "sha_js": js_file}

    async def fake_request(self: GitHubClient, method: str, path: str, **kwargs: Any) -> httpx.Response:
        req = httpx.Request(method, f"https://api.github.com{path}")
        if path == "/repos/octocat/vuln-repo":
            return httpx.Response(
                200,
                request=req,
                json={
                    "name": "vuln-repo",
                    "owner": {"login": "octocat"},
                    "html_url": "https://github.com/octocat/vuln-repo",
                    "default_branch": "main",
                },
            )
        if path == "/repos/octocat/vuln-repo/branches":
            return httpx.Response(200, request=req, json=[{"name": "main"}])
        if path == "/repos/octocat/vuln-repo/branches/main":
            return httpx.Response(200, request=req, json={"name": "main", "commit": {"sha": "vulnsha1"}})
        if path.startswith("/repos/octocat/vuln-repo/git/trees/"):
            return httpx.Response(
                200,
                request=req,
                json={
                    "truncated": False,
                    "tree": [
                        {"path": "app/runner.py", "type": "blob", "sha": "sha_vuln", "size": len(vulnerable_py)},
                        {"path": "web/score.js", "type": "blob", "sha": "sha_js", "size": len(js_file)},
                    ],
                },
            )
        if path.startswith("/repos/octocat/vuln-repo/git/blobs/"):
            sha = path.rsplit("/", 1)[-1]
            encoded = base64.b64encode(blob_map[sha].encode("utf-8")).decode("ascii")
            return httpx.Response(200, request=req, json={"encoding": "base64", "content": encoded})
        return httpx.Response(404, request=req)

    monkeypatch.setattr(GitHubClient, "_request", fake_request)

    reg = client.post(
        "/api/v1/auth/register",
        json={"name": "Sec Ops", "email": email, "password": "StrongPassword123!"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    repo = client.post(
        "/api/v1/repositories/connect",
        headers=headers,
        json={"repository_url": "https://github.com/octocat/vuln-repo"},
    ).json()
    repo_id = repo["id"]
    assert client.post(f"/api/v1/repositories/{repo_id}/index", headers=headers).status_code == 202
    return headers, repo_id


def test_real_static_scanners_secret_redaction_and_reports(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, repo_id = _connect_and_index_vulnerable_repo(client, monkeypatch, "scanner@example.com")

    health = client.get("/api/v1/health").json()
    assert health["scanners"]["ruff"] is True
    assert health["scanners"]["bandit"] is True
    assert health["scanners"]["detect_secrets"] is True

    start = client.post(f"/api/v1/repositories/{repo_id}/analyze", headers=headers)
    assert start.status_code == 202
    job_id = start.json()["job_id"]

    job = client.get(f"/api/v1/analysis/{job_id}", headers=headers).json()
    assert job["status"] in ("completed", "completed_with_warnings")
    scanner_meta = job["summary"]["scanner_metadata"]
    assert scanner_meta["ruff"]["available"] is True
    assert scanner_meta["bandit"]["available"] is True
    assert scanner_meta["detect_secrets"]["available"] is True

    findings = client.get(f"/api/v1/analysis/{job_id}/findings", headers=headers).json()["items"]
    sources = {f["scanner_source"] for f in findings}
    assert "bandit" in sources
    assert "ruff" in sources or "python_ast" in sources

    # Verify hardcoded secret values are REDACTED across findings and reports
    serialized_findings = str(findings)
    assert "SuperSecretPassValue987!" not in serialized_findings
    assert "AKIAIOSFODNN7EXAMPLE" not in serialized_findings

    # Test on-demand code review endpoint
    rev = client.post(f"/api/v1/analysis/{job_id}/review", headers=headers)
    assert rev.status_code == 200
    assert rev.json()["total_recommendations"] >= 1

    # Test on-demand test generation for a specific target function
    gen = client.post(
        f"/api/v1/analysis/{job_id}/generate-tests",
        headers=headers,
        json={"file_path": "web/score.js", "function_name": "formatScore"},
    )
    assert gen.status_code == 200
    assert gen.json()["items"][0]["function_name"] == "formatScore"
    assert gen.json()["items"][0]["validation_status"] == "syntax_valid"

    # Architecture endpoint
    arch = client.get(f"/api/v1/repositories/{repo_id}/architecture", headers=headers)
    assert arch.status_code == 200
    assert arch.json()["architecture"]["overview"]

    # JSON and Markdown Report export with secret redaction verified
    rep_json = client.get(f"/api/v1/repositories/{repo_id}/report", headers=headers)
    assert rep_json.status_code == 200
    assert "SuperSecretPassValue987!" not in rep_json.text
    assert "AKIAIOSFODNN7EXAMPLE" not in rep_json.text

    rep_md = client.get(
        f"/api/v1/repositories/{repo_id}/report",
        headers=headers,
        params={"format": "markdown"},
    )
    assert rep_md.status_code == 200
    assert "# REPOSYN Repository Intelligence Report" in rep_md.text
    assert "SuperSecretPassValue987!" not in rep_md.text

    # Analytics summary reflects actual DB records
    analytics = client.get("/api/v1/analytics/summary", headers=headers)
    assert analytics.status_code == 200
    a_data = analytics.json()
    assert a_data["total_repositories"] == 1
    assert a_data["completed_jobs"] == 1
    assert a_data["total_findings"] == len(findings)


def test_syntax_validation_catches_invalid_generated_tests() -> None:
    ok_py, err_py = validate_generated_test_syntax("def test_ok():\n    assert 1 == 1\n", "python")
    assert ok_py == "syntax_valid"
    assert err_py is None

    bad_py, err_bad_py = validate_generated_test_syntax("def test_broken(:\n    pass\n", "python")
    assert bad_py == "syntax_invalid"
    assert err_bad_py

    ok_js, _ = validate_generated_test_syntax("export function t() { return 1; }", "javascript")
    assert ok_js == "syntax_valid"

    bad_js, err_bad_js = validate_generated_test_syntax("function oops( { return ;", "javascript")
    assert bad_js == "syntax_invalid"
    assert err_bad_js
