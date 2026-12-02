"""Health check endpoint reporting real backend subsystem status."""

from __future__ import annotations

from pathlib import Path
import shutil
import sys

from fastapi import APIRouter

from app.core.config import get_settings
from app.database.session import check_database_connection
from app.schemas.common import HealthResponse

router = APIRouter(tags=["Health"])


def resolve_tool_binary(name: str) -> str | None:
    """Locate CLI tools inside the active Python environment Scripts/bin dir or PATH."""
    py_dir = Path(sys.executable).resolve().parent
    for candidate in (py_dir / f"{name}.exe", py_dir / name):
        if candidate.exists():
            return str(candidate)
    return shutil.which(name)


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
            "ruff": resolve_tool_binary("ruff") is not None,
            "bandit": resolve_tool_binary("bandit") is not None,
            "semgrep": resolve_tool_binary("semgrep") is not None,
            "detect_secrets": resolve_tool_binary("detect-secrets") is not None,
        },
    )
