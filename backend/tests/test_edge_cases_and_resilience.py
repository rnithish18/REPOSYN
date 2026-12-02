"""Phase 8 edge-case, failure-resilience, security, and cross-user isolation tests."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.services.llm_provider import LLMProvider


def _register(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"name": "Edge Tester", "email": email, "password": "StrongPassword123!"},
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_llm_provider_outage_falls_back_without_leaking_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_key = "gsk_TestSuperSecretGroqKeyValue1234567890"
    monkeypatch.setenv("GROQ_API_KEY", fake_key)
    get_settings.cache_clear()

    provider = LLMProvider()

    async def failing_ollama(self: LLMProvider, **kwargs: Any):
        from app.services.llm_provider import LLMGenerationResult

        return LLMGenerationResult(
            content=None,
            provider_used="deterministic_only",
            model_used=None,
            used_live_llm=False,
            notice="Ollama unavailable",
        )

    monkeypatch.setattr(LLMProvider, "_call_ollama", failing_ollama)

    # Mock AsyncGroq inside _call_groq to raise
    class BrokenCompletions:
        async def create(self, **kwargs: Any):
            raise ConnectionError(f"Upstream outage for key {fake_key}")

    class BrokenChat:
        completions = BrokenCompletions()

    class BrokenGroq:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.chat = BrokenChat()

    import app.services.llm_provider as llm_mod

    monkeypatch.setattr(llm_mod, "AsyncGroq", BrokenGroq)

    res = await provider.generate(
        system_prompt="You are REPOSYN",
        user_prompt="Summarize app.py",
        preferred_provider="groq",
    )
    assert res.used_live_llm is False
    assert res.provider_used == "deterministic_only"
    assert fake_key not in (res.notice or "")


def test_health_reports_degraded_when_db_unavailable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.api.v1.health as health_mod

    monkeypatch.setattr(health_mod, "check_database_connection", lambda: (False, "OperationalError"))
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "degraded"
    assert data["database"]["connected"] is False
    assert data["database"]["dialect"] == "unavailable"


def test_cross_user_isolation_across_jobs_findings_chat_and_reports(client: TestClient) -> None:
    user_a = _register(client, "usera@example.com")
    user_b = _register(client, "userb@example.com")

    repo_a = client.post("/api/v1/repositories/connect-sample", headers=user_a).json()
    repo_id = repo_a["id"]
    job_id = client.post(f"/api/v1/repositories/{repo_id}/analyze", headers=user_a).json()["job_id"]
    findings = client.get(f"/api/v1/analysis/{job_id}/findings", headers=user_a).json()["items"]
    assert len(findings) >= 1
    finding_id = findings[0]["id"]

    # User B must receive 403 Forbidden across every endpoint targeting User A's resources
    assert client.get(f"/api/v1/repositories/{repo_id}", headers=user_b).status_code == 403
    assert client.get(f"/api/v1/repositories/{repo_id}/dependencies", headers=user_b).status_code == 403
    assert client.get(f"/api/v1/repositories/{repo_id}/report", headers=user_b).status_code == 403
    assert (
        client.post(
            f"/api/v1/repositories/{repo_id}/chat",
            headers=user_b,
            json={"question": "architecture"},
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/analysis/{job_id}", headers=user_b).status_code == 403
    assert client.get(f"/api/v1/analysis/{job_id}/findings", headers=user_b).status_code == 403
    assert (
        client.patch(
            f"/api/v1/findings/{finding_id}",
            headers=user_b,
            json={"status": "confirmed"},
        ).status_code
        == 403
    )
