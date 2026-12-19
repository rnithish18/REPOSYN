"""Unit and API tests for isolated Security Attack Simulator."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.services.attack_simulator import run_security_attack_simulator


def test_attack_simulator_rejects_arbitrary_targets() -> None:
    reg_target = ["https://example.com", "user_repo/app.py"]
    try:
        run_security_attack_simulator(reg_target)
        raise AssertionError("Expected ValueError for non-bundled target")
    except ValueError as exc:
        assert "Unsupported target" in str(exc)


def test_attack_simulator_api_rejects_external_target_and_runs_bundled(
    client: TestClient,
) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "atk_sim@example.com",
            "name": "Attack Simulator Tester",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    bad = client.post(
        "/api/v1/security/attack-simulator",
        json={"targets": ["user_repo"]},
        headers=headers,
    )
    assert bad.status_code == 400

    ok = client.post(
        "/api/v1/security/attack-simulator",
        json={},
        headers=headers,
    )
    assert ok.status_code == 200
    body = ok.json()
    assert "--network=none" in body["container_constraints"]
    if body["status"] == "completed":
        assert body["container_isolated"] is True
        ids = {s["id"] for s in body["scenarios"]}
        assert ids == {"sqli_demo", "xss_demo", "weak_auth_demo"}
        assert all(s["reproduced"] is True for s in body["scenarios"])
    else:
        assert body["container_isolated"] is False
