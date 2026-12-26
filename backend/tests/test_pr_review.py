"""Unit and API tests for read-only GitHub Pull Request Review."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.ingestion.github import GitHubIntegrationError, parse_github_pr_url
from app.services.pr_review import parse_changed_line_numbers, review_github_pull_request


def test_parse_github_pr_url_valid_and_invalid() -> None:
    owner, name, num = parse_github_pr_url("https://github.com/rnithish18/REPOSYN/pull/1")
    assert (owner, name, num) == ("rnithish18", "REPOSYN", 1)

    with pytest.raises(GitHubIntegrationError):
        parse_github_pr_url("https://github.com/rnithish18/REPOSYN")
    with pytest.raises(GitHubIntegrationError):
        parse_github_pr_url("http://github.com/rnithish18/REPOSYN/pull/1")
    with pytest.raises(GitHubIntegrationError):
        parse_github_pr_url("https://gitlab.com/rnithish18/REPOSYN/pull/1")


def test_parse_changed_line_numbers() -> None:
    patch = (
        "@@ -1,2 +1,4 @@\n"
        " def average(items):\n"
        "+    if not items:\n"
        "+        return 0\n"
        "     return sum(items) / len(items)\n"
    )
    changed = parse_changed_line_numbers(patch)
    assert changed == {2, 3}


class _StubGitHubClient:
    async def fetch_pull_request_review_data(self, owner: str, name: str, pr_number: int) -> dict:
        return {
            "owner": owner,
            "name": name,
            "pr_number": pr_number,
            "title": "Add unsafe eval in helper",
            "html_url": f"https://github.com/{owner}/{name}/pull/{pr_number}",
            "state": "open",
            "base_ref": "main",
            "head_ref": "feat/helper",
            "head_sha": "deadbeef1234",
            "changed_files": [
                {
                    "file_path": "pr_helper.py",
                    "status": "added",
                    "additions": 3,
                    "deletions": 0,
                    "changes": 3,
                    "patch": "@@ -0,0 +1,2 @@\n+def compute(expr):\n+    return eval(expr)\n",
                    "content_text": "def compute(expr):\n    return eval(expr)\n\ndef legacy_unchanged(x):\n    return exec(x)\n",
                }
            ],
        }


@pytest.mark.asyncio
async def test_review_github_pull_request_analyzes_only_changed_files() -> None:
    res = await review_github_pull_request(
        "https://github.com/demo/app/pull/42",
        github_client=_StubGitHubClient(),  # type: ignore[arg-type]
    )
    assert res["pr_number"] == 42
    assert len(res["changed_files"]) == 1
    assert len(res["agent_summaries"]) == 3
    assert res["review_summary"]["changed_files_count"] == 1
    assert res["review_summary"]["in_diff_hunk_count"] >= 1
    assert all(f["in_diff_hunk"] is True for f in res["findings"])
    assert any(
        f["file_path"] == "pr_helper.py" and f["line_start"] == 2 and f["in_diff_hunk"] is True
        for f in res["findings"]
    )
    # Unchanged-code findings are separated into existing_findings, not mixed into PR findings
    assert all(f["line_start"] != 5 for f in res["findings"])
    assert any(f["line_start"] == 5 and f["in_diff_hunk"] is False for f in res["existing_findings"])


@pytest.mark.asyncio
async def test_pr_review_proof_reports_added_bug_and_ignores_unchanged_code() -> None:
    """Apply a PR-style diff adding a mutable default bug, and confirm only the added bug is flagged."""
    from app.services.fix_preview import apply_unified_diff

    base_code = (
        "def legacy_unchanged(cache=[]):\n"
        "    return cache\n\n"
        "def stable_sum(a: int, b: int) -> int:\n"
        "    return a + b\n"
    )
    pr_patch = (
        "--- a/sample_pr.py\n"
        "+++ b/sample_pr.py\n"
        "@@ -4,2 +4,6 @@\n"
        " def stable_sum(a: int, b: int) -> int:\n"
        "     return a + b\n"
        "+\n"
        "+def append_tag(tag, tags=[]):\n"
        "+    tags.append(tag)\n"
        "+    return tags\n"
    )
    head_code = apply_unified_diff(base_code, pr_patch, "sample_pr.py")

    class _PRProofClient:
        async def fetch_pull_request_review_data(self, owner: str, name: str, pr_number: int) -> dict:
            return {
                "owner": owner,
                "name": name,
                "pr_number": pr_number,
                "title": "Add append_tag helper",
                "html_url": f"https://github.com/{owner}/{name}/pull/{pr_number}",
                "state": "open",
                "base_ref": "main",
                "head_ref": "feat/tags",
                "head_sha": "beef12345678",
                "changed_files": [
                    {
                        "file_path": "sample_pr.py",
                        "status": "modified",
                        "additions": 4,
                        "deletions": 0,
                        "changes": 4,
                        "patch": pr_patch,
                        "content_text": head_code,
                    }
                ],
            }

    res = await review_github_pull_request(
        "https://github.com/demo/sample/pull/99",
        github_client=_PRProofClient(),  # type: ignore[arg-type]
    )
    assert any(
        f["file_path"] == "sample_pr.py"
        and f["line_start"] == 7
        and f["in_diff_hunk"] is True
        and "mutable" in (f["title"] + " " + f["category"]).lower()
        for f in res["findings"]
    )
    assert all(f["line_start"] not in (1, 2, 4, 5) for f in res["findings"])
    assert any(f["line_start"] == 1 and f["in_diff_hunk"] is False for f in res["existing_findings"])


def test_review_pr_api_endpoint_rejects_invalid_url_and_returns_findings(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "pr_reviewer@example.com", "name": "PR Reviewer", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    bad = client.post(
        "/api/v1/repositories/review-pr",
        json={"pr_url": "https://github.com/demo/app"},
        headers=headers,
    )
    assert bad.status_code == 400

    async def _fake_review(pr_url: str, **kwargs):
        return {
            "owner": "demo",
            "name": "app",
            "pr_number": 7,
            "title": "Demo PR",
            "html_url": pr_url,
            "state": "open",
            "base_ref": "main",
            "head_ref": "fix/7",
            "head_sha": "abc123",
            "review_summary": {
                "overview": "Reviewed 1 changed file (+2/-0 lines).",
                "risk_level": "high",
                "changed_files_count": 1,
                "additions_total": 2,
                "deletions_total": 0,
                "in_diff_hunk_count": 1,
                "severity_counts": {"critical": 0, "high": 1, "medium": 0, "low": 0, "info": 0},
                "highlights": ["pr_helper.py:2 [high] Dynamic code execution via `eval()`"],
            },
            "changed_files": [
                {
                    "file_path": "pr_helper.py",
                    "status": "modified",
                    "additions": 2,
                    "deletions": 0,
                    "patch_preview": "@@ -1,1 +1,2 @@\n+return eval(x)",
                }
            ],
            "agent_summaries": [{"agent_name": "security_guardian", "status": "completed"}],
            "findings": [
                {
                    "agent": "security_guardian",
                    "type": "security",
                    "category": "code_injection",
                    "severity": "high",
                    "title": "Dynamic code execution via `eval()`",
                    "description": "eval() executes arbitrary code.",
                    "file_path": "pr_helper.py",
                    "line_start": 2,
                    "line_end": 2,
                    "in_diff_hunk": True,
                    "evidence": "return eval(x)",
                    "recommendation": "Use ast.literal_eval().",
                    "scanner_source": "python_ast_security",
                    "rule_id": "SEC_DANGEROUS_EVAL",
                }
            ],
        }

    monkeypatch.setattr("app.api.v1.analysis.review_github_pull_request", _fake_review)
    ok = client.post(
        "/api/v1/repositories/review-pr",
        json={"pr_url": "https://github.com/demo/app/pull/7"},
        headers=headers,
    )
    assert ok.status_code == 200
    data = ok.json()
    assert data["pr_number"] == 7
    assert data["findings"][0]["file_path"] == "pr_helper.py"
    assert data["findings"][0]["in_diff_hunk"] is True
