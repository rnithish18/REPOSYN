"""Unit and API tests for Scan Comparison and Repository Health Score."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.session import get_engine
from app.models import AnalysisJob, Finding, RepoFile, Repository, TestSuggestion, User
from app.services.health_and_compare import HEALTH_SCORE_FORMULA


def test_health_score_and_scan_comparison_end_to_end(client: TestClient) -> None:
    email = "health_compare@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "name": "Health Tester", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    with Session(bind=get_engine()) as db:
        user = db.query(User).filter(User.email == email).one()
        repo = Repository(
            user_id=user.id,
            owner="demo",
            name="health-repo",
            repo_url="https://github.com/demo/health-repo",
            branch="main",
            default_branch="main",
        )
        db.add(repo)
        db.flush()
        repo_id = repo.id

        rf = RepoFile(
            repo_id=repo_id,
            file_path="app.py",
            language="python",
            size_bytes=120,
            line_count=50,
            content_hash="hash1",
            content_text="def f1(): pass\ndef f2(): pass\n",
            symbols_json={
                "functions": [
                    {"name": "f1", "line_start": 1, "line_end": 50, "complexity": 12},
                    {"name": "f2", "line_start": 51, "line_end": 60, "complexity": 2},
                ]
            },
        )
        db.add(rf)
        db.commit()

    # 0 scans -> no placeholders
    r0 = client.get(f"/api/v1/repositories/{repo_id}/health-score", headers=headers)
    assert r0.status_code == 200
    d0 = r0.json()
    assert d0["scan_count"] == 0
    assert d0["current_score"] is None
    assert d0["trend"] == []
    assert d0["formula"] == HEALTH_SCORE_FORMULA

    t1 = datetime.now(UTC) - timedelta(hours=1)
    t2 = datetime.now(UTC)
    with Session(bind=get_engine()) as db:
        user = db.query(User).filter(User.email == email).one()
        job1 = AnalysisJob(
            repo_id=repo_id,
            user_id=user.id,
            status="completed",
            created_at=t1,
        )
        db.add(job1)
        db.flush()
        job1_id = job1.id
        db.add_all(
            [
                Finding(
                    job_id=job1_id,
                    repo_id=repo_id,
                    agent_name="bug_hunter",
                    type="bug",
                    category="logic",
                    severity="high",
                    title="Old bug fixed later",
                    description="desc",
                    file_path="app.py",
                    line_start=10,
                    scanner_source="bug_hunter",
                    rule_id="BUG-1",
                    status="needs_review",
                ),
                Finding(
                    job_id=job1_id,
                    repo_id=repo_id,
                    agent_name="security_guardian",
                    type="security",
                    category="injection",
                    severity="medium",
                    title="Persistent warning",
                    description="desc",
                    file_path="app.py",
                    line_start=20,
                    scanner_source="bandit",
                    rule_id="B101",
                    status="needs_review",
                ),
            ]
        )
        db.commit()

    # 1 scan -> exact 1 trend point, no synthetic placeholder, and compare says "Run another scan to compare"
    r1 = client.get(f"/api/v1/repositories/{repo_id}/health-score", headers=headers)
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["scan_count"] == 1
    assert len(d1["trend"]) == 1
    # 1 file (scale=1.0): severity high(5)+medium(2)=7.0; complexity 1/2=12.5;
    # coverage gap 2/2=25.0; score = 100 - 7.0 - 12.5 - 25.0 = 55.5
    assert d1["current_score"] == 55.5

    cmp_one = client.get(f"/api/v1/repositories/{repo_id}/compare", headers=headers)
    assert cmp_one.status_code == 200
    cmp_one_data = cmp_one.json()
    assert cmp_one_data["comparable"] is False
    assert cmp_one_data["message"] == "Run another scan to compare"
    assert cmp_one_data["new_count"] is None

    with Session(bind=get_engine()) as db:
        user = db.query(User).filter(User.email == email).one()
        job2 = AnalysisJob(
            repo_id=repo_id,
            user_id=user.id,
            status="completed",
            created_at=t2,
        )
        db.add(job2)
        db.flush()
        job2_id = job2.id
        db.add_all(
            [
                Finding(
                    job_id=job2_id,
                    repo_id=repo_id,
                    agent_name="security_guardian",
                    type="security",
                    category="injection",
                    severity="medium",
                    title="Persistent warning",
                    description="desc",
                    file_path="app.py",
                    line_start=20,
                    scanner_source="bandit",
                    rule_id="B101",
                    status="needs_review",
                ),
                Finding(
                    job_id=job2_id,
                    repo_id=repo_id,
                    agent_name="bug_hunter",
                    type="bug",
                    category="null_check",
                    severity="low",
                    title="Newly introduced low issue",
                    description="desc",
                    file_path="app.py",
                    line_start=35,
                    scanner_source="ruff",
                    rule_id="R1",
                    status="needs_review",
                ),
                TestSuggestion(
                    job_id=job2_id,
                    repo_id=repo_id,
                    file_path="app.py",
                    function_name="f1",
                    framework="pytest",
                    test_code="def test_f1(): assert True\n",
                    validation_status="valid",
                ),
            ]
        )
        db.commit()

    # 2 scans -> trend has 2 real points
    r2 = client.get(f"/api/v1/repositories/{repo_id}/health-score", headers=headers)
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["scan_count"] == 2
    assert len(d2["trend"]) == 2
    assert d2["trend"][1]["score"] > d2["trend"][0]["score"]

    # Same-job compare rejected with 400
    same = client.get(
        f"/api/v1/repositories/{repo_id}/compare",
        params={"base_job_id": job1_id, "target_job_id": job1_id},
        headers=headers,
    )
    assert same.status_code == 400

    # Two-job compare
    cmp_resp = client.get(
        f"/api/v1/repositories/{repo_id}/compare",
        params={"base_job_id": job1_id, "target_job_id": job2_id},
        headers=headers,
    )
    assert cmp_resp.status_code == 200
    cmp_data = cmp_resp.json()
    assert cmp_data["comparable"] is True
    assert cmp_data["new_count"] == 1
    assert cmp_data["resolved_count"] == 1
    assert cmp_data["unchanged_count"] == 1
    assert cmp_data["new_findings"][0]["rule_id"] == "R1"
    assert cmp_data["resolved_findings"][0]["rule_id"] == "BUG-1"
    assert cmp_data["unchanged_findings"][0]["rule_id"] == "B101"

    # Evolution timeline (with stubbed GitHubClient so offline test verifies recurring findings + commits)
    async def _fake_timeline(*args, **kwargs):
        return (
            [
                {
                    "sha": "abc123def456",
                    "message": "fix: update app.py",
                    "author": "Dev",
                    "committed_at": "2026-12-18T10:00:00Z",
                    "files_changed": 1,
                }
            ],
            [{"file_path": "app.py", "commit_touches": 2, "total_changes": 18}],
        )

    import app.services.health_and_compare as hc_mod

    orig_client = hc_mod.GitHubClient

    class _FakeGH:
        fetch_commit_timeline = _fake_timeline

    hc_mod.GitHubClient = _FakeGH  # type: ignore[assignment]
    try:
        evo = client.get(f"/api/v1/repositories/{repo_id}/evolution", headers=headers)
    finally:
        hc_mod.GitHubClient = orig_client  # type: ignore[assignment]
    assert evo.status_code == 200
    evo_data = evo.json()
    assert evo_data["scan_count"] == 2
    assert evo_data["commits"][0]["sha"] == "abc123def456"
    assert evo_data["most_changed_files"][0]["file_path"] == "app.py"
    assert evo_data["recurring_finding_files"][0]["file_path"] == "app.py"
    assert evo_data["recurring_finding_files"][0]["scan_occurrences"] == 2
