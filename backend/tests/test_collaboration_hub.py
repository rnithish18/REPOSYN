"""RBAC and end-to-end API tests for Stage 7: Collaboration Hub."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.session import get_engine
from app.models import AnalysisJob, Finding, Repository, User


def _register_and_headers(client: TestClient, email: str, name: str) -> tuple[str, dict[str, str]]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "name": name, "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    user_id = reg.json()["user"]["id"]
    return user_id, {"Authorization": f"Bearer {token}"}


def test_collaboration_hub_rbac_assignments_comments_and_activity(
    client: TestClient,
) -> None:
    owner_id, owner_h = _register_and_headers(client, "ws_owner@example.com", "Owner User")
    rev_id, rev_h = _register_and_headers(client, "ws_reviewer@example.com", "Reviewer User")
    viewer_id, viewer_h = _register_and_headers(client, "ws_viewer@example.com", "Viewer User")
    _outsider_id, outsider_h = _register_and_headers(client, "ws_outsider@example.com", "Outsider")

    with Session(bind=get_engine()) as db:
        owner = db.get(User, owner_id)
        assert owner is not None
        repo = Repository(
            user_id=owner.id,
            owner="demo",
            name="collab-repo",
            repo_url="https://github.com/demo/collab-repo",
            branch="main",
            default_branch="main",
        )
        db.add(repo)
        db.flush()
        job = AnalysisJob(repo_id=repo.id, user_id=owner.id, status="completed")
        db.add(job)
        db.flush()
        finding = Finding(
            job_id=job.id,
            repo_id=repo.id,
            agent_name="bug_hunter",
            type="bug",
            category="logic",
            severity="high",
            title="Null check missing",
            description="desc",
            file_path="app.py",
            line_start=10,
            scanner_source="bug_hunter",
            status="needs_review",
        )
        db.add(finding)
        db.commit()
        repo_id = repo.id
        finding_id = finding.id

    # Owner creates workspace
    ws_resp = client.post(
        "/api/v1/workspaces",
        json={"name": "Security Triage Team", "description": "Core triage", "repo_id": repo_id},
        headers=owner_h,
    )
    assert ws_resp.status_code == 201
    ws_id = ws_resp.json()["id"]
    assert ws_resp.json()["my_role"] == "owner"

    # Owner adds reviewer & viewer
    r1 = client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        json={"email": "ws_reviewer@example.com", "role": "reviewer"},
        headers=owner_h,
    )
    assert r1.status_code == 200
    r2 = client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        json={"email": "ws_viewer@example.com", "role": "viewer"},
        headers=owner_h,
    )
    assert r2.status_code == 200

    # Outsider gets 403 on all workspace endpoints
    assert client.get(f"/api/v1/workspaces/{ws_id}", headers=outsider_h).status_code == 403
    assert client.get(f"/api/v1/workspaces/{ws_id}/assignments", headers=outsider_h).status_code == 403
    assert client.get(f"/api/v1/workspaces/{ws_id}/activities", headers=outsider_h).status_code == 403

    # Reviewer cannot add members (403), but CAN assign findings, update status, and comment
    assert (
        client.post(
            f"/api/v1/workspaces/{ws_id}/members",
            json={"email": "ws_outsider@example.com", "role": "viewer"},
            headers=rev_h,
        ).status_code
        == 403
    )

    assign_resp = client.post(
        f"/api/v1/workspaces/{ws_id}/findings/{finding_id}/assign",
        json={"assignee_user_id": rev_id, "status": "in_progress"},
        headers=rev_h,
    )
    assert assign_resp.status_code == 200
    assert assign_resp.json()["status"] == "in_progress"

    # Viewer can read assignments & comments, but gets 403 on write actions
    assert client.get(f"/api/v1/workspaces/{ws_id}/assignments", headers=viewer_h).status_code == 200
    assert (
        client.post(
            f"/api/v1/workspaces/{ws_id}/findings/{finding_id}/assign",
            json={"assignee_user_id": viewer_id, "status": "open"},
            headers=viewer_h,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/workspaces/{ws_id}/findings/{finding_id}/status",
            json={"status": "resolved"},
            headers=viewer_h,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/workspaces/{ws_id}/findings/{finding_id}/comments",
            json={"body": "Viewer should not post"},
            headers=viewer_h,
        ).status_code
        == 403
    )

    # Reviewer posts comment and resolves finding
    c_resp = client.post(
        f"/api/v1/workspaces/{ws_id}/findings/{finding_id}/comments",
        json={"body": "Added guard and verified."},
        headers=rev_h,
    )
    assert c_resp.status_code == 201
    st_resp = client.patch(
        f"/api/v1/workspaces/{ws_id}/findings/{finding_id}/status",
        json={"status": "resolved"},
        headers=rev_h,
    )
    assert st_resp.status_code == 200
    assert st_resp.json()["status"] == "resolved"

    # Activity history contains workspace_created, member_role_updated, finding_assigned, comment_added, finding_status_updated
    acts = client.get(f"/api/v1/workspaces/{ws_id}/activities", headers=viewer_h).json()
    actions = {a["action"] for a in acts}
    assert {"workspace_created", "member_role_updated", "finding_assigned", "comment_added", "finding_status_updated"}.issubset(actions)
