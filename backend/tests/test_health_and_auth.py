"""Tests for Phase 1 foundation: health, authentication, secret redaction, and encryption."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.redaction import redact_secrets
from app.core.security import (
    decrypt_secret,
    encrypt_secret,
    hash_password,
    verify_password,
)


def test_home_and_health(client: TestClient) -> None:
    home_resp = client.get("/")
    assert home_resp.status_code == 200
    assert home_resp.json()["message"] == "Welcome to REPOSYN"

    health_resp = client.get("/api/v1/health")
    assert health_resp.status_code == 200
    data = health_resp.json()
    assert data["status"] == "online"
    assert data["project"] == "REPOSYN"
    assert data["database"]["connected"] is True


def test_register_login_and_me_flow(client: TestClient) -> None:
    reg_resp = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Nithish",
            "email": "Nithish@Example.com",
            "password": "StrongPassword123!",
        },
    )
    assert reg_resp.status_code == 201
    reg_data = reg_resp.json()
    assert reg_data["access_token"]
    assert reg_data["user"]["email"] == "nithish@example.com"
    assert "password" not in str(reg_data)

    # Duplicate email returns 409
    dup_resp = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Duplicate",
            "email": "nithish@example.com",
            "password": "StrongPassword123!",
        },
    )
    assert dup_resp.status_code == 409

    # Wrong password returns 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "nithish@example.com", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    # Valid login
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "nithish@example.com", "password": "StrongPassword123!"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    # Protected route requires token
    unauth = client.get("/api/v1/auth/me")
    assert unauth.status_code == 401

    me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["name"] == "Nithish"


def test_settings_encrypts_github_token(client: TestClient) -> None:
    reg_resp = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Security Tester",
            "email": "sec@example.com",
            "password": "StrongPassword123!",
        },
    )
    token = reg_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    put_resp = client.put(
        "/api/v1/auth/settings",
        headers=headers,
        json={
            "preferred_provider": "ollama",
            "preferred_model": "qwen2.5-coder:7b",
            "github_token": "ghp_1234567890abcdefghijklmnopqrstuv",
        },
    )
    assert put_resp.status_code == 200
    body = put_resp.json()
    assert body["has_github_token"] is True
    assert "ghp_" not in str(body)

    revoked = client.put(
        "/api/v1/auth/settings",
        headers=headers,
        json={"preferred_provider": "auto", "clear_github_token": True},
    )
    assert revoked.status_code == 200
    assert revoked.json()["has_github_token"] is False


def test_password_hashing_encryption_and_redaction() -> None:
    hashed = hash_password("MySecretPass99!")
    assert hashed != "MySecretPass99!"
    assert verify_password("MySecretPass99!", hashed) is True
    assert verify_password("WrongPass", hashed) is False

    encrypted = encrypt_secret("ghp_superSecretTokenValue1234567890")
    assert "ghp_superSecret" not in encrypted
    assert decrypt_secret(encrypted) == "ghp_superSecretTokenValue1234567890"

    sample = (
        "GITHUB_TOKEN='ghp_1234567890abcdefghijklmnopqrstuv'\n"
        "GROQ_API_KEY=gsk_abcdefghijklmnopqrstuvwxyz123456\n"
        "password = \"hunter2secret\"\n"
        "url = https://alice:topsecret@github.com/org/repo"
    )
    redacted = redact_secrets(sample)
    assert "ghp_1234567890" not in redacted
    assert "gsk_abcdefghij" not in redacted
    assert "hunter2secret" not in redacted
    assert "topsecret" not in redacted
