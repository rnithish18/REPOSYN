"""Unit and API tests for Fix Preview unified-diff generation and Docker Proof Mode verification."""

from __future__ import annotations

import subprocess
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.session import get_engine
from app.services.fix_preview import (
    apply_unified_diff,
    extract_unified_diff,
    generate_and_verify_fix_preview,
)
from app.services.llm_provider import LLMGenerationResult


def test_extract_unified_diff_strips_fences():
    raw = (
        "Here is the fix:\n"
        "```diff\n"
        "--- a/math_utils.py\n"
        "+++ b/math_utils.py\n"
        "@@ -1,2 +1,4 @@\n"
        " def average(items):\n"
        "+    if not items:\n"
        "+        return 0\n"
        "     return sum(items) / len(items)\n"
        "```\n"
    )
    diff = extract_unified_diff(raw)
    assert diff.startswith("--- a/math_utils.py")
    assert "+    if not items:" in diff


def test_apply_unified_diff_applies_cleanly_and_rejects_path_traversal():
    original = "def average(items):\n    return sum(items) / len(items)\n"
    diff = (
        "--- a/math_utils.py\n"
        "+++ b/math_utils.py\n"
        "@@ -1,2 +1,4 @@\n"
        " def average(items):\n"
        "+    if not items:\n"
        "+        return 0\n"
        "     return sum(items) / len(items)\n"
    )
    patched = apply_unified_diff(original, diff, "math_utils.py")
    assert "if not items:\n        return 0\n" in patched
    # Original string remains untouched
    assert "if not items" not in original

    bad_path_diff = diff.replace("b/math_utils.py", "b/../secret.py")
    with pytest.raises(ValueError, match="unexpected file"):
        apply_unified_diff(original, bad_path_diff, "math_utils.py")


class _StubLLM:
    def __init__(self, content: str, used_live_llm: bool = True) -> None:
        self._content = content
        self._used_live_llm = used_live_llm

    async def generate(self, **kwargs):
        return LLMGenerationResult(
            content=self._content,
            provider_used="groq" if self._used_live_llm else "none",
            model_used="qwen/qwen3.8-27b" if self._used_live_llm else "none",
            used_live_llm=self._used_live_llm,
            notice=None if self._used_live_llm else "No API key",
        )


@pytest.mark.asyncio
async def test_fix_preview_verified_vs_unverified_in_sandbox(monkeypatch):
    finding = SimpleNamespace(
        id="find-1",
        type="bug",
        category="zero_division",
        title="ZeroDivisionError on empty list",
        severity="high",
        file_path="math_utils.py",
        line_start=1,
        line_end=2,
        description="Divides by len(items) without checking empty input.",
        suggested_fix="Return 0 when items is empty.",
    )
    original_code = "def average(items):\n    return sum(items) / len(items)\n"
    repo_file = SimpleNamespace(file_path="math_utils.py", content_text=original_code)

    good_diff = (
        "--- a/math_utils.py\n"
        "+++ b/math_utils.py\n"
        "@@ -1,2 +1,4 @@\n"
        " def average(items):\n"
        "+    if not items:\n"
        "+        return 0\n"
        "     return sum(items) / len(items)\n"
    )

    monkeypatch.setattr("app.services.fix_preview._is_docker_ready", lambda: (True, "29.10.1"))
    monkeypatch.setattr(
        "app.services.fix_preview.subprocess.run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args[0], returncode=0, stdout="PASSED 1 test(s)\n", stderr=""
        ),
    )

    res_verified = await generate_and_verify_fix_preview(
        finding, [repo_file], llm=_StubLLM(good_diff)
    )
    assert res_verified["verification_status"] == "Verified"
    assert res_verified["container_isolated"] is True
    assert res_verified["provider_used"] == "groq"
    assert "return sum(items) / len(items)" in res_verified["before_code"]
    assert "if not items:" in res_verified["after_code"]
    assert repo_file.content_text == original_code

    monkeypatch.setattr(
        "app.services.fix_preview.subprocess.run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args[0], returncode=1, stdout="", stderr="ZeroDivisionError\n"
        ),
    )
    res_unverified = await generate_and_verify_fix_preview(
        finding, [repo_file], llm=_StubLLM(good_diff)
    )
    assert res_unverified["verification_status"] == "Unverified"
    assert res_unverified["container_isolated"] is True

    # Non-Python file must never be marked Verified and must return explicit reason
    ts_finding = SimpleNamespace(
        id="find-ts",
        type="bug",
        category="null_check",
        title="Possible undefined access",
        severity="medium",
        file_path="src/ext.ts",
        line_start=1,
        line_end=1,
        description="Missing null check.",
        suggested_fix="Add guard.",
    )
    ts_file = SimpleNamespace(file_path="src/ext.ts", content_text="export const x = a.b;\n")
    ts_diff = "--- a/src/ext.ts\n+++ b/src/ext.ts\n@@ -1,1 +1,1 @@\n-export const x = a.b;\n+export const x = a?.b;\n"
    res_ts = await generate_and_verify_fix_preview(
        ts_finding, [ts_file], llm=_StubLLM(ts_diff)
    )
    assert res_ts["verification_status"] == "Unverified"
    assert res_ts["verification_label"] == "Unverified: automatic verification is only available for Python"
    assert res_ts["container_isolated"] is False


def test_fix_preview_api_endpoint_rejects_non_bug_and_returns_preview(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    email = "fixpreview_tester@example.com"
    password = "StrongPassword123!"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "name": "Fix Preview Tester", "password": password},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Seed a repo, job, file, and two findings (one bug, one security) via DB session
    from app.models import AnalysisJob, Finding, RepoFile, Repository, User

    with Session(bind=get_engine()) as db:
        user = db.query(User).filter(User.email == email).one()
        repo = Repository(
            user_id=user.id,
            owner="demo",
            name="fix-preview-demo",
            repo_url="https://github.com/demo/fix-preview-demo",
            branch="main",
            default_branch="main",
        )
        db.add(repo)
        db.flush()
        rf = RepoFile(
            repo_id=repo.id,
            file_path="calc.py",
            language="python",
            size_bytes=55,
            line_count=2,
            content_hash="abc123",
            content_text="def average(items):\n    return sum(items) / len(items)\n",
        )
        job = AnalysisJob(
            repo_id=repo.id,
            user_id=user.id,
            status="completed",
        )
        db.add_all([rf, job])
        db.flush()
        bug_finding = Finding(
            job_id=job.id,
            repo_id=repo.id,
            agent_name="bug_hunter",
            type="bug",
            category="zero_division",
            severity="high",
            title="ZeroDivisionError on empty list",
            description="Empty input causes ZeroDivisionError.",
            file_path="calc.py",
            line_start=1,
            line_end=2,
            scanner_source="bug_hunter",
            confidence=0.9,
            status="needs_review",
        )
        sec_finding = Finding(
            job_id=job.id,
            repo_id=repo.id,
            agent_name="security_guardian",
            type="security",
            category="hardcoded_secret",
            severity="medium",
            title="Hardcoded string",
            description="Security finding",
            file_path="calc.py",
            line_start=1,
            line_end=1,
            scanner_source="bandit",
            confidence=0.8,
            status="needs_review",
        )
        db.add_all([bug_finding, sec_finding])
        db.commit()
        job_id = job.id
        bug_id = bug_finding.id
        sec_id = sec_finding.id

    resp_sec = client.post(
        f"/api/v1/analysis/{job_id}/findings/{sec_id}/fix-preview",
        headers=headers,
    )
    assert resp_sec.status_code == 400

    async def _fake_preview(finding, repo_files, **kwargs):
        return {
            "finding_id": finding.id,
            "patched_file_path": finding.file_path,
            "patch_diff": "--- a/calc.py\n+++ b/calc.py\n@@ -1,2 +1,4 @@\n",
            "verification_status": "Verified",
            "provider_used": "groq",
            "model_used": "qwen/qwen3.8-27b",
            "container_isolated": True,
            "test_output": "PASSED 1 test(s)",
            "error": None,
        }

    monkeypatch.setattr("app.api.v1.analysis.generate_and_verify_fix_preview", _fake_preview)
    resp_bug = client.post(
        f"/api/v1/analysis/{job_id}/findings/{bug_id}/fix-preview",
        headers=headers,
    )
    assert resp_bug.status_code == 200
    body = resp_bug.json()
    assert body["verification_status"] == "Verified"
    assert body["patched_file_path"] == "calc.py"
