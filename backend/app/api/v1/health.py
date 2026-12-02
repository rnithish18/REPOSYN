"""Health check endpoint reporting real backend subsystem status."""

from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import APIRouter

from app.core.config import get_settings
from app.database.session import check_database_connection
from app.schemas.common import HealthResponse

router = APIRouter(tags=["Health"])


def _tool_available(name: str) -> bool:
    return shutil.which(name) is not None


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Report actual API, database, vector store, inference, and scanner status."""
    settings = get_settings()
    db_ok, db_detail = check_database_connection()
    chroma_path = Path(settings.chroma_persist_dir)

    groq_ready = bool(settings.groq_api_key.strip())
    return HealthResponse(
        status="online" if db_ok else "degraded",
        project=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        database={
            "connected": db_ok,
            "dialect": db_detail if db_ok else "unavailable",
        },
        vector_store={
            "provider": "chromadb",
            "persist_dir_exists": chroma_path.exists(),
        },
        inference={
            "groq_configured": groq_ready,
            "groq_model": settings.effective_groq_model if groq_ready else None,
            "ollama_base_url": settings.ollama_base_url,
            "ollama_model": settings.ollama_model,
            "mode": "groq" if groq_ready else "deterministic_or_ollama",
        },
        scanners={
            "ruff": _tool_available("ruff"),
            "bandit": _tool_available("bandit"),
            "semgrep": _tool_available("semgrep"),
            "detect_secrets": _tool_available("detect-secrets"),
        },
    )
