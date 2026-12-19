"""Unit and API tests for Stage 5: RepoMind (docs + explain-function) and Test Generator Pro."""

from __future__ import annotations

import subprocess

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.session import get_engine
from app.models import AnalysisJob, Finding, RepoFile, Repository, User


def test_repomind_and_test_generator_pro_endpoints(
    client: TestClient, monkeypatch
) -> None:
    email = "stage5@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "name": "Stage5 Tester", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    with Session(bind=get_engine()) as db:
        user = db.query(User).filter(User.email == email).one()
        repo = Repository(
            user_id=user.id,
            owner="demo",
            name="stage5-app",
            repo_url="https://github.com/demo/stage5-app",
            branch="main",
            default_branch="main",
        )
        db.add(repo)
        db.flush()
        repo_id = repo.id

        rf = RepoFile(
            repo_id=repo_id,
            file_path="math_ops.py",
            language="python",
            size_bytes=90,
            line_count=4,
            content_hash="h1",
            content_text="def safe_div(a, b):\n    if b == 0:\n        return 0\n    return a / b\n",
            symbols_json={
                "functions": [
                    {"name": "safe_div", "line_start": 1, "line_end": 4, "complexity": 2},
                    {"name": "other_fn", "line_start": 5, "line_end": 6, "complexity": 1},
                ],
                "classes": [],
            },
        )
        job = AnalysisJob(repo_id=repo_id, user_id=user.id, status="completed")
        db.add_all([rf, job])
        db.flush()
        job_id = job.id
        finding = Finding(
            job_id=job_id,
            repo_id=repo_id,
            agent_name="bug_hunter",
            type="bug",
            category="zero_division",
            severity="high",
            title="ZeroDivisionError in safe_div",
            description="Division by zero risk.",
            file_path="math_ops.py",
            line_start=1,
            line_end=4,
            scanner_source="bug_hunter",
            status="resolved",
        )
        db.add(finding)
        db.commit()
        finding_id = finding.id

    # 1. RepoMind docs
    docs_resp = client.post(f"/api/v1/repositories/{repo_id}/repomind/docs", headers=headers)
    assert docs_resp.status_code == 200
    docs_data = docs_resp.json()
    assert "math_ops.py" in docs_data["markdown"]
    assert docs_data["citations"][0]["file_path"] == "math_ops.py"

    # 2. RepoMind explain-function
    exp_resp = client.post(
        f"/api/v1/repositories/{repo_id}/repomind/explain-function",
        json={"file_path": "math_ops.py", "function_name": "safe_div"},
        headers=headers,
    )
    assert exp_resp.status_code == 200
    exp_data = exp_resp.json()
    assert exp_data["found"] is True
    assert exp_data["line_start"] == 1
    assert exp_data["line_end"] == 4

    # 3. Coverage gaps
    gaps_resp = client.get(f"/api/v1/repositories/{repo_id}/coverage-gaps", headers=headers)
    assert gaps_resp.status_code == 200
    assert gaps_resp.json()["uncovered_count"] == 2

    # 4. Regression test for bug
    reg_resp = client.post(
        f"/api/v1/analysis/{job_id}/findings/{finding_id}/regression-test",
        headers=headers,
    )
    assert reg_resp.status_code == 200
    test_item = reg_resp.json()
    assert test_item["validation_status"] == "syntax_valid"
    test_id = test_item["id"]

    # 5. Run generated test in sandbox
    monkeypatch.setattr("app.services.test_pro._is_docker_ready", lambda: (True, "29.10.1"))
    monkeypatch.setattr(
        "app.services.test_pro.subprocess.run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=args[0], returncode=0, stdout="PASSED 1 test(s)\n", stderr=""
        ),
    )
    run_resp = client.post(f"/api/v1/tests/{test_id}/run-sandbox", headers=headers)
    assert run_resp.status_code == 200
    run_data = run_resp.json()
    assert run_data["passed"] is True
    assert run_data["container_isolated"] is True
