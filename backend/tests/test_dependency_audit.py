"""Unit and API tests for Docker-sandboxed Dependency Vulnerability Scan (pip-audit & npm audit)."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.session import get_engine
from app.models import AnalysisJob, RepoFile, Repository, User
from app.services.dependency_audit import (
    parse_npm_audit_json,
    parse_pip_audit_json,
    run_dependency_vulnerability_scan,
)


def test_parse_pip_audit_json_extracts_package_version_advisory_and_fix() -> None:
    sample = json.dumps(
        {
            "dependencies": [
                {
                    "name": "requests",
                    "version": "2.19.0",
                    "vulns": [
                        {
                            "id": "GHSA-x84v-xcm2-53pg",
                            "fix_versions": ["2.31.0"],
                            "description": "Improper proxy-authorization handling.",
                        }
                    ],
                },
                {"name": "pydantic", "version": "2.10.0", "vulns": []},
            ]
        }
    )
    findings = parse_pip_audit_json(sample, "requirements.txt")
    assert len(findings) == 1
    f = findings[0]
    assert f["package"] == "requests"
    assert f["version"] == "2.19.0"
    assert f["advisory_id"] == "GHSA-x84v-xcm2-53pg"
    assert f["fixed_version"] == "2.31.0"
    assert f["scanner_source"] == "pip-audit"


def test_parse_npm_audit_json_extracts_package_version_advisory_and_fix() -> None:
    sample = json.dumps(
        {
            "vulnerabilities": {
                "lodash": {
                    "name": "lodash",
                    "severity": "high",
                    "range": "<4.17.21",
                    "fixAvailable": {"name": "lodash", "version": "4.17.21"},
                    "via": [
                        {
                            "source": 1096920,
                            "title": "Prototype Pollution in lodash",
                            "severity": "high",
                            "range": "<4.17.21",
                            "url": "https://github.com/advisories/GHSA-35jh-r3h4-6jhm",
                        }
                    ],
                }
            }
        }
    )
    findings = parse_npm_audit_json(sample, "package-lock.json")
    assert len(findings) == 1
    f = findings[0]
    assert f["package"] == "lodash"
    assert f["version"] == "<4.17.21"
    assert f["advisory_id"] == "1096920"
    assert f["fixed_version"] == "lodash@4.17.21"
    assert f["scanner_source"] == "npm-audit"


def test_dependency_scan_reports_unavailable_instead_of_silent_zero(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.services.dependency_audit._check_docker_and_image",
        lambda: (False, "Docker daemon not running"),
    )
    res = run_dependency_vulnerability_scan(
        [{"file_path": "requirements.txt", "content_text": "requests==2.19.0\n"}]
    )
    assert res["pip_audit_status"] == "unavailable"
    assert res["npm_audit_status"] == "skipped"
    assert res["container_isolated"] is False
    assert any("Docker daemon not running" in n for n in res["notices"])


def test_dependency_scan_endpoint_persists_security_findings(
    client: TestClient, monkeypatch
) -> None:
    email = "dep_audit@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "name": "Dep Auditor", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    with Session(bind=get_engine()) as db:
        user = db.query(User).filter(User.email == email).one()
        repo = Repository(
            user_id=user.id,
            owner="demo",
            name="dep-repo",
            repo_url="https://github.com/demo/dep-repo",
            branch="main",
            default_branch="main",
        )
        db.add(repo)
        db.flush()
        rf = RepoFile(
            repo_id=repo.id,
            file_path="requirements.txt",
            language="text",
            size_bytes=20,
            line_count=1,
            content_hash="h1",
            content_text="requests==2.19.0\n",
        )
        job = AnalysisJob(
            repo_id=repo.id,
            user_id=user.id,
            status="completed",
        )
        db.add_all([rf, job])
        db.commit()
        job_id = job.id

    def _fake_scan(files):
        return {
            "pip_audit_status": "completed",
            "npm_audit_status": "skipped",
            "container_isolated": True,
            "notices": [],
            "findings": [
                {
                    "package": "requests",
                    "version": "2.19.0",
                    "advisory_id": "GHSA-x84v-xcm2-53pg",
                    "fixed_version": "2.31.0",
                    "severity": "high",
                    "file_path": "requirements.txt",
                    "scanner_source": "pip-audit",
                    "rule_id": "GHSA-x84v-xcm2-53pg",
                    "title": "Vulnerable dependency: requests==2.19.0 (GHSA-x84v-xcm2-53pg)",
                    "description": "Upgrade requests to 2.31.0",
                    "evidence": "package=requests version=2.19.0 advisory=GHSA-x84v-xcm2-53pg fixed_version=2.31.0",
                    "recommendation": "Upgrade requests to 2.31.0.",
                }
            ],
        }

    monkeypatch.setattr("app.api.v1.analysis.run_dependency_vulnerability_scan", _fake_scan)
    resp = client.post(f"/api/v1/analysis/{job_id}/dependency-scan", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["pip_audit_status"] == "completed"
    assert body["findings_added"] == 1
    assert body["vulnerabilities"][0]["package"] == "requests"
    assert body["vulnerabilities"][0]["fixed_version"] == "2.31.0"
