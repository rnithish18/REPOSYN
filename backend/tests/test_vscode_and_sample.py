"""Phase 7 tests: VS Code extension API endpoints and sample fixture repository flow."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _auth_headers(client: TestClient, email: str) -> dict[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"name": "VS Code Dev", "email": email, "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    return {"Authorization": f"Bearer {reg.json()['access_token']}"}


def test_vscode_single_file_commands(client: TestClient) -> None:
    headers = _auth_headers(client, "vsc1@example.com")
    sample_py = (
        "import subprocess\n\n"
        "def run_job(cmd: str, cache=[]):\n"
        "    return subprocess.run(cmd, shell=True)\n"
    )

    analyze = client.post(
        "/api/v1/vscode/analyze-file",
        headers=headers,
        json={"file_path": "src/worker.py", "language": "python", "content": sample_py},
    )
    assert analyze.status_code == 200
    assert len(analyze.json()["findings"]) >= 2

    bugs = client.post(
        "/api/v1/vscode/find-bugs",
        headers=headers,
        json={"file_path": "src/worker.py", "language": "python", "content": sample_py},
    )
    assert bugs.status_code == 200
    assert any("Mutable default" in f["title"] or "Shell" in f["title"] for f in bugs.json()["findings"])

    review = client.post(
        "/api/v1/vscode/review-file",
        headers=headers,
        json={"file_path": "src/worker.py", "language": "python", "content": sample_py},
    )
    assert review.status_code == 200

    explain = client.post(
        "/api/v1/vscode/explain",
        headers=headers,
        json={"file_path": "src/worker.py", "language": "python", "content": sample_py, "selection": "def run_job(cmd: str, cache=[]):"},
    )
    assert explain.status_code == 200
    assert "run_job" in explain.json()["explanation"]

    tests = client.post(
        "/api/v1/vscode/generate-tests",
        headers=headers,
        json={"file_path": "src/worker.py", "language": "python", "content": sample_py},
    )
    assert tests.status_code == 200
    assert len(tests.json()["tests"]) == 1
    assert tests.json()["tests"][0]["validation_status"] == "syntax_valid"


def test_vscode_workspace_requires_consent_and_runs_pipeline(client: TestClient) -> None:
    headers = _auth_headers(client, "vsc2@example.com")

    denied = client.post(
        "/api/v1/vscode/analyze-workspace",
        headers=headers,
        json={
            "workspace_name": "my-local-project",
            "consent_confirmed": False,
            "files": [{"file_path": "main.py", "content": "def hi(): return 1\n"}],
        },
    )
    assert denied.status_code == 400

    accepted = client.post(
        "/api/v1/vscode/analyze-workspace",
        headers=headers,
        json={
            "workspace_name": "my-local-project",
            "consent_confirmed": True,
            "files": [
                {"file_path": "main.py", "content": "def hi(x=[]):\n    return len(x)\n"},
                {"file_path": ".env", "content": "SECRET=must_be_filtered"},
            ],
        },
    )
    assert accepted.status_code == 202
    data = accepted.json()
    assert data["files_indexed"] == 1
    assert data["files_skipped"] == 1

    job = client.get(f"/api/v1/analysis/{data['job_id']}", headers=headers)
    assert job.status_code == 200
    assert job.json()["status"] in ("completed", "completed_with_warnings")


def test_sample_fixture_connect_and_full_analysis(client: TestClient) -> None:
    headers = _auth_headers(client, "sample@example.com")
    repo = client.post("/api/v1/repositories/connect-sample", headers=headers)
    assert repo.status_code == 201
    repo_data = repo.json()
    assert repo_data["source_type"] == "sample_fixture"
    assert repo_data["indexing_status"] == "indexed"
    assert repo_data["file_count"] == 6

    start = client.post(f"/api/v1/repositories/{repo_data['id']}/analyze", headers=headers)
    assert start.status_code == 202
    job = client.get(f"/api/v1/analysis/{start.json()['job_id']}", headers=headers).json()
    assert job["summary"]["total_findings"] >= 3
