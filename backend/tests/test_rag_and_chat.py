"""Phase 4 tests: semantic chunking, ChromaDB retrieval, and repository-grounded chat."""

from __future__ import annotations

import base64
from typing import Any, Dict

from fastapi.testclient import TestClient
import httpx
import pytest

from app.indexing.chunker import chunk_source_file
from app.indexing.vector_store import query_repository_chunks, upsert_repository_chunks
from app.ingestion.github import GitHubClient
from app.parsing.python_parser import parse_python_source
from app.services.llm_provider import LLMGenerationResult, LLMProvider


def test_semantic_chunker_redacts_secrets_and_preserves_lines() -> None:
    src = """import os

API_TOKEN = "ghp_1234567890abcdefghijklmnopqrstuv"

def connect_database(dsn: str) -> str:
    return dsn.strip()

class AuthManager:
    def verify_user(self, token: str) -> bool:
        return bool(token)
"""
    symbols = parse_python_source(src, "app/db.py")
    chunks = chunk_source_file(
        repo_id="repo-1",
        branch="main",
        file_path="app/db.py",
        language="python",
        content=src,
        symbols=symbols,
    )
    assert len(chunks) >= 3
    joined = "\n".join(c.chunk_text for c in chunks)
    assert "ghp_1234567890" not in joined
    fn_chunk = next(c for c in chunks if c.symbol_name == "connect_database")
    assert fn_chunk.line_start == 5
    assert fn_chunk.line_end == 6


def test_chromadb_repo_isolation_and_retrieval() -> None:
    src_a = """def authenticate_jwt_token(token: str) -> dict:
    return {"sub": token}
"""
    src_b = """def calculate_invoice_tax(amount: float) -> float:
    return amount * 0.18
"""
    chunks_a = chunk_source_file(
        repo_id="repo-alpha",
        branch="main",
        file_path="auth/jwt_handler.py",
        language="python",
        content=src_a,
        symbols=parse_python_source(src_a, "auth/jwt_handler.py"),
    )
    chunks_b = chunk_source_file(
        repo_id="repo-beta",
        branch="main",
        file_path="billing/tax.py",
        language="python",
        content=src_b,
        symbols=parse_python_source(src_b, "billing/tax.py"),
    )

    assert upsert_repository_chunks("repo-alpha", chunks_a) == len(chunks_a)
    assert upsert_repository_chunks("repo-beta", chunks_b) == len(chunks_b)

    hits_a = query_repository_chunks("repo-alpha", "Where is jwt token authentication implemented?")
    assert len(hits_a) >= 1
    assert hits_a[0].file_path == "auth/jwt_handler.py"
    assert all(h.file_path != "billing/tax.py" for h in hits_a)


def test_chat_api_citations_insufficient_evidence_and_llm_framing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {
        "sha_auth": (
            "def verify_session_token(token: str) -> bool:\n"
            "    return token.startswith('sess_')\n"
        ),
        "sha_db": (
            "def get_database_pool(url: str) -> str:\n"
            "    return f'pool:{url}'\n"
        ),
    }

    async def fake_request(self: GitHubClient, method: str, path: str, **kwargs: Any) -> httpx.Response:
        req = httpx.Request(method, f"https://api.github.com{path}")
        if path == "/repos/octocat/rag-repo":
            return httpx.Response(
                200,
                request=req,
                json={
                    "name": "rag-repo",
                    "owner": {"login": "octocat"},
                    "html_url": "https://github.com/octocat/rag-repo",
                    "default_branch": "main",
                },
            )
        if path == "/repos/octocat/rag-repo/branches":
            return httpx.Response(200, request=req, json=[{"name": "main"}])
        if path == "/repos/octocat/rag-repo/branches/main":
            return httpx.Response(200, request=req, json={"name": "main", "commit": {"sha": "ragsha"}})
        if path.startswith("/repos/octocat/rag-repo/git/trees/"):
            return httpx.Response(
                200,
                request=req,
                json={
                    "truncated": False,
                    "tree": [
                        {"path": "app/auth.py", "type": "blob", "sha": "sha_auth", "size": 75},
                        {"path": "app/database.py", "type": "blob", "sha": "sha_db", "size": 65},
                    ],
                },
            )
        if path.startswith("/repos/octocat/rag-repo/git/blobs/"):
            sha = path.rsplit("/", 1)[-1]
            encoded = base64.b64encode(files[sha].encode("utf-8")).decode("ascii")
            return httpx.Response(200, request=req, json={"encoding": "base64", "content": encoded})
        return httpx.Response(404, request=req)

    monkeypatch.setattr(GitHubClient, "_request", fake_request)

    reg = client.post(
        "/api/v1/auth/register",
        json={"name": "RAG Tester", "email": "rag@example.com", "password": "StrongPassword123!"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    repo = client.post(
        "/api/v1/repositories/connect",
        headers=headers,
        json={"repository_url": "https://github.com/octocat/rag-repo"},
    ).json()
    repo_id = repo["id"]
    assert client.post(f"/api/v1/repositories/{repo_id}/index", headers=headers).status_code == 202

    # 1) Deterministic fallback chat when no LLM key configured
    resp1 = client.post(
        f"/api/v1/repositories/{repo_id}/chat",
        headers=headers,
        json={"question": "Where is verify_session_token authentication implemented?"},
    )
    assert resp1.status_code == 200
    body1 = resp1.json()
    assert body1["sufficient_evidence"] is True
    assert body1["provider_used"] == "retrieval_evidence_only"
    assert any(c["file_path"] == "app/auth.py" for c in body1["citations"])

    # 2) Insufficient evidence query refuses to hallucinate
    resp2 = client.post(
        f"/api/v1/repositories/{repo_id}/chat",
        headers=headers,
        json={"question": "Explain the quantum kubernetes rust kernel driver."},
    )
    assert resp2.status_code == 200
    body2 = resp2.json()
    assert body2["sufficient_evidence"] is False
    assert body2["citations"] == []
    assert "could not find sufficient evidence" in body2["answer"].lower()

    # 3) Live LLM framing test
    captured: Dict[str, str] = {}

    async def fake_llm(self: LLMProvider, **kwargs: Any) -> LLMGenerationResult:
        captured["system"] = kwargs["system_prompt"]
        captured["user"] = kwargs["user_prompt"]
        return LLMGenerationResult(
            content="Database pooling is defined in `app/database.py:1-2` via `get_database_pool`.",
            provider_used="groq",
            model_used="llama-3.3-70b-versatile",
            used_live_llm=True,
        )

    monkeypatch.setattr(LLMProvider, "generate", fake_llm)
    resp3 = client.post(
        f"/api/v1/repositories/{repo_id}/chat",
        headers=headers,
        json={"question": "Which function handles database connections?"},
    )
    assert resp3.status_code == 200
    body3 = resp3.json()
    assert body3["provider_used"] == "groq"
    assert "<untrusted_repository_context>" in captured["user"]
    assert "app/database.py" in body3["answer"]

    # 4) Chat history persists all turns and can be cleared
    hist = client.get(f"/api/v1/repositories/{repo_id}/chat", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()["items"]) == 6

    cleared = client.delete(f"/api/v1/repositories/{repo_id}/chat", headers=headers)
    assert cleared.status_code == 204
    assert client.get(f"/api/v1/repositories/{repo_id}/chat", headers=headers).json()["items"] == []
