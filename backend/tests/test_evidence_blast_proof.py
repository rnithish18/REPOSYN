"""Tests for Evidence Trail, Blast Radius, and Proof Mode (Items 7, 8, 9)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.analysis.evidence_trail import validate_finding_evidence
from app.models import DependencyEdge, Finding, RepoFile, Repository
from app.parsing.blast_radius import compute_blast_radius
from app.services.proof_mode import (
    SANDBOX_CONSTRAINTS,
    build_hardened_docker_command,
    run_proof_mode_for_finding,
)


def _auth_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"name": "Feature Tester", "email": email, "password": "StrongPassword123!"},
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_evidence_trail_validation_and_redaction() -> None:
    repo = Repository(
        id="repo-1",
        user_id="user-1",
        repo_url="https://github.com/org/app",
        name="app",
        owner="org",
        branch="main",
        default_branch="main",
        commit_sha="abc1234",
    )
    rf = RepoFile(
        id="rf-1",
        repo_id="repo-1",
        file_path="app/auth.py",
        language="python",
        size_bytes=100,
        line_count=3,
        content_hash="h1",
        content_text="def check():\n    token = 'ghp_123456789012345678901234567890123456'\n    return True\n",
    )
    file_map = {"app/auth.py": rf}

    f_ok = Finding(
        id="f-1",
        job_id="j-1",
        repo_id="repo-1",
        type="security",
        category="secret",
        severity="high",
        title="Token",
        description="desc",
        file_path="app/auth.py",
        line_start=2,
        line_end=2,
    )
    res_ok = validate_finding_evidence(f_ok, repo, file_map)
    assert res_ok["evidence_status"] == "verified"
    assert res_ok["commit_sha"] == "abc1234"
    assert res_ok["line_valid"] is True
    assert "ghp_123456789012345678901234567890123456" not in res_ok["source_excerpt"]

    f_oob = Finding(
        id="f-2",
        job_id="j-1",
        repo_id="repo-1",
        type="bug",
        category="logic",
        severity="medium",
        title="OOB",
        description="desc",
        file_path="app/auth.py",
        line_start=99,
        line_end=100,
    )
    res_oob = validate_finding_evidence(f_oob, repo, file_map)
    assert res_oob["evidence_status"] == "partial_line_mismatch"
    assert res_oob["line_valid"] is False

    f_missing = Finding(
        id="f-3",
        job_id="j-1",
        repo_id="repo-1",
        type="bug",
        category="logic",
        severity="low",
        title="Missing",
        description="desc",
        file_path="app/missing.py",
        line_start=1,
        line_end=1,
    )
    res_missing = validate_finding_evidence(f_missing, repo, file_map)
    assert res_missing["evidence_status"] == "missing_file"
    assert res_missing["file_exists"] is False


def test_blast_radius_direct_transitive_and_callers() -> None:
    files = [
        RepoFile(
            id="f1",
            repo_id="r1",
            file_path="core/pricing.py",
            language="python",
            size_bytes=80,
            line_count=3,
            content_hash="h1",
            content_text="def calc_total(xs):\n    return sum(xs)\n",
        ),
        RepoFile(
            id="f2",
            repo_id="r1",
            file_path="services/order.py",
            language="python",
            size_bytes=120,
            line_count=4,
            content_hash="h2",
            content_text="from core.pricing import calc_total\ndef create_order(xs):\n    return calc_total(xs)\n",
        ),
        RepoFile(
            id="f3",
            repo_id="r1",
            file_path="api/checkout.py",
            language="python",
            size_bytes=120,
            line_count=4,
            content_hash="h3",
            content_text="from services.order import create_order\ndef post_checkout(xs):\n    return create_order(xs)\n",
        ),
    ]
    edges = [
        DependencyEdge(
            id="e1",
            repo_id="r1",
            source_file="services/order.py",
            target_file="core/pricing.py",
            relation="imports",
        ),
        DependencyEdge(
            id="e2",
            repo_id="r1",
            source_file="api/checkout.py",
            target_file="services/order.py",
            relation="imports",
        ),
    ]
    res = compute_blast_radius(
        repo_files=files,
        dependency_edges=edges,
        target_file="core/pricing.py",
        symbol_name="calc_total",
    )
    assert res["metrics"]["direct_dependents"] == 1
    assert res["metrics"]["transitive_dependents"] == 1
    assert res["metrics"]["caller_count"] == 1
    assert res["impacted_symbols"][0]["caller_symbol"] == "create_order"
    assert {f["file_path"]: f["hop"] for f in res["impacted_files"]} == {
        "services/order.py": 1,
        "api/checkout.py": 2,
    }


def test_proof_mode_hardened_constraints_and_fail_closed(monkeypatch, tmp_path) -> None:
    cmd = build_hardened_docker_command(tmp_path)
    joined = " ".join(cmd)
    for flag in SANDBOX_CONSTRAINTS:
        assert flag in joined
    assert "--network=none" in cmd
    assert "GROQ_API_KEY" not in joined

    monkeypatch.setattr("app.services.proof_mode._is_docker_ready", lambda: (False, "Docker missing"))
    finding = Finding(
        id="f-bug",
        job_id="j-1",
        repo_id="r-1",
        type="bug",
        category="mutable_default",
        severity="medium",
        title="Mutable default argument",
        description="desc",
        file_path="app/orders.py",
        line_start=2,
        line_end=2,
    )
    rf = RepoFile(
        id="rf-1",
        repo_id="r-1",
        file_path="app/orders.py",
        language="python",
        size_bytes=80,
        line_count=3,
        content_hash="h1",
        content_text="def add_item(x, items=[]):\n    items.append(x)\n    return items\n",
    )
    res = run_proof_mode_for_finding(finding, [rf])
    assert res["status"] == "sandbox_unavailable"
    assert res["confirmed_bug"] is False
    assert res["container_isolated"] is False
    assert res["syntax_status"] == "syntax_valid"
    assert "def test_reproduce_mutable_default_add_item" in res["test_code"]


def test_evidence_blast_proof_endpoints_e2e(client: TestClient, monkeypatch) -> None:
    headers = _auth_headers(client, "ebp-e2e@reposyn.dev")
    monkeypatch.setattr("app.services.proof_mode._is_docker_ready", lambda: (False, "Docker unavailable"))

    sample = client.post("/api/v1/repositories/connect-sample", headers=headers)
    assert sample.status_code == 201
    repo_id = sample.json()["id"]

    blast = client.get(
        f"/api/v1/repositories/{repo_id}/blast-radius",
        params={"file_path": "web/currency.js", "symbol_name": "formatCurrency"},
        headers=headers,
    )
    assert blast.status_code == 200
    blast_data = blast.json()
    assert blast_data["metrics"]["direct_dependents"] >= 1
    assert any(f["file_path"] == "web/summary.js" for f in blast_data["impacted_files"])

    start = client.post(f"/api/v1/repositories/{repo_id}/analyze", headers=headers, json={})
    assert start.status_code == 202
    job_id = start.json()["job_id"]

    trail = client.get(f"/api/v1/analysis/{job_id}/evidence-trail", headers=headers)
    assert trail.status_code == 200
    trail_data = trail.json()
    assert trail_data["total_checked"] >= 1
    assert trail_data["verified_count"] >= 1

    findings = client.get(f"/api/v1/analysis/{job_id}/findings", headers=headers).json()["items"]
    assert findings
    prove = client.post(
        f"/api/v1/analysis/{job_id}/findings/{findings[0]['id']}/prove",
        headers=headers,
    )
    assert prove.status_code == 200
    assert prove.json()["status"] == "sandbox_unavailable"
    assert "--network=none" in prove.json()["container_constraints"]


def test_bug_hunter_suppresses_escaped_html_xss_false_positive() -> None:
    from app.agents.bug_agent import _is_escaped_html_false_positive

    ts_src = (
        "function escapeHtml(raw: string): string { return raw; }\n"
        "const card = `<div class=\"card\">\n"
        "  <span class=\"badge ${sevClass}\">${escapeHtml(f.severity)}</span>\n"
        "  <h3>${escapeHtml(f.title)}</h3>\n"
        "</div>`;\n"
    )
    assert _is_escaped_html_false_positive(
        "Potential XSS via unescaped HTML injection in results panel",
        "Template literal interpolates unescaped finding fields.",
        ts_src,
        2,
        5,
    )
    unsafe_src = (
        "function escapeHtml(raw: string): string { return raw; }\n"
        "const card = `<h3>${f.title}</h3>`;\n"
    )
    assert not _is_escaped_html_false_positive(
        "Potential XSS via unescaped HTML injection",
        "Unescaped title",
        unsafe_src,
        2,
        2,
    )


def test_bug_hunter_reports_mixed_escaped_and_unescaped_xss() -> None:
    from app.agents.bug_agent import _is_escaped_html_false_positive

    mixed_src = (
        "function escapeHtml(raw: string): string { return raw; }\n"
        "const card = `<div class=\"card\">\n"
        "  <span class=\"badge\">${escapeHtml(f.severity)}</span>\n"
        "  <h3>${f.title}</h3>\n"
        "</div>`;\n"
    )
    assert not _is_escaped_html_false_positive(
        "Potential XSS via unescaped HTML injection in results panel",
        "One field is escaped but f.title is unescaped.",
        mixed_src,
        2,
        5,
    )
