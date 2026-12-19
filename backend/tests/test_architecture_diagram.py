"""Unit and API tests for grounded AI Architecture Generator."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.session import get_engine
from app.models import DependencyEdge, RepoFile, Repository, User


def test_architecture_diagram_endpoint_builds_grounded_layers_and_marks_uncertain_edges(
    client: TestClient,
) -> None:
    email = "arch_diagram@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "name": "Arch Tester", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    with Session(bind=get_engine()) as db:
        user = db.query(User).filter(User.email == email).one()
        repo = Repository(
            user_id=user.id,
            owner="demo",
            name="arch-app",
            repo_url="https://github.com/demo/arch-app",
            branch="main",
            default_branch="main",
        )
        db.add(repo)
        db.flush()
        repo_id = repo.id

        db.add_all(
            [
                RepoFile(
                    repo_id=repo_id,
                    file_path="apps/web/src/pages/DashboardPage.tsx",
                    language="typescript",
                    size_bytes=80,
                    line_count=10,
                    content_hash="h1",
                    content_text="export const DashboardPage = () => null;",
                    symbols_json={"imports": [{"module": "axios"}]},
                ),
                RepoFile(
                    repo_id=repo_id,
                    file_path="apps/web/package.json",
                    language="json",
                    size_bytes=80,
                    line_count=5,
                    content_hash="h2",
                    content_text='{"dependencies": {"axios": "^1.0.0"}}',
                ),
                RepoFile(
                    repo_id=repo_id,
                    file_path="backend/app/api/v1/routes.py",
                    language="python",
                    size_bytes=80,
                    line_count=5,
                    content_hash="h3",
                    content_text="from sqlalchemy import select\n",
                    symbols_json={"imports": [{"module": "sqlalchemy"}]},
                ),
                RepoFile(
                    repo_id=repo_id,
                    file_path="backend/app/models/user.py",
                    language="python",
                    size_bytes=80,
                    line_count=5,
                    content_hash="h4",
                    content_text="class User: pass\n",
                ),
                RepoFile(
                    repo_id=repo_id,
                    file_path="backend/app/services/worker.py",
                    language="python",
                    size_bytes=80,
                    line_count=5,
                    content_hash="h5",
                    content_text="import httpx\n",
                    symbols_json={"imports": [{"module": "httpx"}]},
                ),
                DependencyEdge(
                    repo_id=repo_id,
                    source_file="backend/app/api/v1/routes.py",
                    target_file="backend/app/services/worker.py",
                    relation="internal_import",
                ),
            ]
        )
        db.commit()

    resp = client.get(f"/api/v1/repositories/{repo_id}/architecture-diagram", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_files_scanned"] == 5
    layer_ids = {n["id"] for n in data["nodes"]}
    assert layer_ids == {"frontend", "backend", "database", "services"}

    edges_by_id = {e["id"]: e for e in data["edges"]}
    assert edges_by_id["frontend->backend"]["uncertain"] is True
    assert edges_by_id["backend->services"]["uncertain"] is False
    assert edges_by_id["backend->database"]["uncertain"] is False
