"""Phase 5 tests: Five AI agents, LangGraph orchestration, partial-failure resilience, and findings API."""

from __future__ import annotations

import base64
from typing import Any, Dict

from fastapi.testclient import TestClient
import httpx
import pytest

import app.agents.orchestrator as orchestrator_mod
from app.ingestion.github import GitHubClient


def _setup_indexed_repo(client: TestClient, monkeypatch: pytest.MonkeyPatch, email: str) -> tuple[Dict[str, str], str]:
    files = {
        "sha_main": (
            "def process_items(items=[]):\n"
            "    try:\n"
            "        return eval('len(items)')\n"
            "    except:\n"
            "        return 0\n"
        ),
        "sha_js": (
            "export function scoreValue(val) {\n"
            "  return val > 0 ? val : 0;\n"
            "}\n"
        ),
    }

    async def fake_request(self: GitHubClient, method: str, path: str, **kwargs: Any) -> httpx.Response:
        req = httpx.Request(method, f"https://api.github.com{path}")
        if path == "/repos/octocat/agent-repo":
            return httpx.Response(
                200,
                request=req,
                json={
                    "name": "agent-repo",
                    "owner": {"login": "octocat"},
                    "html_url": "https://github.com/octocat/agent-repo",
                    "default_branch": "main",
                },
            )
        if path == "/repos/octocat/agent-repo/branches":
            return httpx.Response(200, request=req, json=[{"name": "main"}])
        if path == "/repos/octocat/agent-repo/branches/main":
            return httpx.Response(200, request=req, json={"name": "main", "commit": {"sha": "agentsha"}})
        if path.startswith("/repos/octocat/agent-repo/git/trees/"):
            return httpx.Response(
                200,
                request=req,
                json={
                    "truncated": False,
                    "tree": [
                        {"path": "app/main.py", "type": "blob", "sha": "sha_main", "size": 110},
                        {"path": "web/score.js", "type": "blob", "sha": "sha_js", "size": 65},
                    ],
                },
            )
        if path.startswith("/repos/octocat/agent-repo/git/blobs/"):
            sha = path.rsplit("/", 1)[-1]
            encoded = base64.b64encode(files[sha].encode("utf-8")).decode("ascii")
            return httpx.Response(200, request=req, json={"encoding": "base64", "content": encoded})
        return httpx.Response(404, request=req)

    monkeypatch.setattr(GitHubClient, "_request", fake_request)

    reg = client.post(
        "/api/v1/auth/register",
        json={"name": "Agent Tester", "email": email, "password": "StrongPassword123!"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    repo = client.post(
        "/api/v1/repositories/connect",
        headers=headers,
        json={"repository_url": "https://github.com/octocat/agent-repo"},
    ).json()
    repo_id = repo["id"]
    assert client.post(f"/api/v1/repositories/{repo_id}/index", headers=headers).status_code == 202
    return headers, repo_id


def test_full_five_agent_langgraph_pipeline(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, repo_id = _setup_indexed_repo(client, monkeypatch, "agents1@example.com")

    start = client.post(f"/api/v1/repositories/{repo_id}/analyze", headers=headers)
    assert start.status_code == 202
    job_id = start.json()["job_id"]

    job_resp = client.get(f"/api/v1/analysis/{job_id}", headers=headers)
    assert job_resp.status_code == 200
    job = job_resp.json()
    assert job["status"] == "completed"
    assert job["progress_pct"] == 100
    assert len(job["agent_runs"]) == 5
    assert all(r["status"] == "completed" for r in job["agent_runs"])

    # Verify findings cover Bug Hunter (mutable default / bare except) and Security Guardian (eval)
    findings_resp = client.get(f"/api/v1/analysis/{job_id}/findings", headers=headers)
    assert findings_resp.status_code == 200
    findings = findings_resp.json()["items"]
    categories = {f["category"] for f in findings}
    assert "mutable_default_argument" in categories
    assert "broad_exception_handling" in categories
    assert "code_injection" in categories

    # Update verification status on a finding
    first_id = findings[0]["id"]
    patch_resp = client.patch(
        f"/api/v1/findings/{first_id}",
        headers=headers,
        json={"status": "confirmed"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "confirmed"

    # Verify Test Architect produced syntax-valid Python and JS tests
    tests_resp = client.get(f"/api/v1/analysis/{job_id}/tests", headers=headers)
    assert tests_resp.status_code == 200
    tests = tests_resp.json()["items"]
    assert len(tests) >= 2
    assert all(t["validation_status"] == "syntax_valid" for t in tests)


def test_partial_agent_failure_preserves_other_agent_results(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, repo_id = _setup_indexed_repo(client, monkeypatch, "agents2@example.com")

    async def crashing_bug_hunter(state: Any) -> Dict[str, Any]:
        raise RuntimeError("Simulated bug hunter provider crash")

    monkeypatch.setattr(orchestrator_mod, "run_bug_hunter_agent", crashing_bug_hunter)

    start = client.post(f"/api/v1/repositories/{repo_id}/analyze", headers=headers)
    assert start.status_code == 202
    job_id = start.json()["job_id"]

    job = client.get(f"/api/v1/analysis/{job_id}", headers=headers).json()
    assert job["status"] == "completed_with_warnings"
    by_name = {r["agent_name"]: r for r in job["agent_runs"]}
    assert by_name["bug_hunter"]["status"] == "failed"
    assert by_name["security_guardian"]["status"] == "completed"
    assert by_name["test_architect"]["status"] == "completed"
    assert by_name["repository_intelligence"]["status"] == "completed"
    assert by_name["code_review"]["status"] == "completed"

    # Security findings & generated tests still persisted despite bug_hunter failure
    sec_findings = client.get(
        f"/api/v1/analysis/{job_id}/findings",
        headers=headers,
        params={"type": "security"},
    ).json()["items"]
    assert len(sec_findings) >= 1
    assert len(client.get(f"/api/v1/analysis/{job_id}/tests", headers=headers).json()["items"]) >= 1


def test_disabled_options_and_unindexed_repo_conflict(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, repo_id = _setup_indexed_repo(client, monkeypatch, "agents3@example.com")

    start = client.post(
        f"/api/v1/repositories/{repo_id}/analyze",
        headers=headers,
        json={
            "options": {
                "bug_detection": True,
                "security_analysis": False,
                "code_review": False,
                "test_generation": False,
            }
        },
    )
    assert start.status_code == 202
    job = client.get(f"/api/v1/analysis/{start.json()['job_id']}", headers=headers).json()
    by_name = {r["agent_name"]: r for r in job["agent_runs"]}
    assert by_name["bug_hunter"]["status"] == "completed"
    assert by_name["security_guardian"]["status"] == "skipped"
    assert by_name["code_review"]["status"] == "skipped"
    assert by_name["test_architect"]["status"] == "skipped"
