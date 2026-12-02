"""Application configuration loaded securely from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve repository root so backend works whether invoked from backend/ or project root
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    """Typed runtime configuration for the REPOSYN API and workers."""

    model_config = SettingsConfigDict(
        env_file=str(DEFAULT_ENV_FILE) if DEFAULT_ENV_FILE.exists() else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "REPOSYN"
    app_version: str = "1.0.0"
    app_env: str = Field(default="development", alias="APP_ENV")
    secret_key: str = Field(
        default="dev-only-ephemeral-secret-change-me-in-production",
        alias="SECRET_KEY",
    )
    access_token_expire_minutes: int = 60 * 24

    database_url: str = Field(
        default="postgresql+psycopg://reposyn:localpassword@localhost:5432/reposyn",
        alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    chroma_persist_dir: str = Field(
        default=str(PROJECT_ROOT / "chroma_data"),
        alias="CHROMA_PERSIST_DIR",
    )

    frontend_url: str = Field(default="http://localhost:5173", alias="FRONTEND_URL")
    github_token: str = Field(default="", alias="GITHUB_TOKEN")

    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_model: str = Field(default="llama-3.3-70b-versatile", alias="GROQ_MODEL")
    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str = Field(default="qwen2.5-coder:7b", alias="OLLAMA_MODEL")

    embedding_model: str = Field(default="all-MiniLM-L6-v2", alias="EMBEDDING_MODEL")
    enable_sentence_transformers: bool = Field(
        default=True, alias="ENABLE_SENTENCE_TRANSFORMERS"
    )

    # Safety and ingestion bounds
    max_repo_files: int = 250
    max_file_size_bytes: int = 200_000
    max_total_repo_bytes: int = 5_000_000
    github_timeout_seconds: float = 20.0
    analysis_timeout_seconds: int = 240
    agent_timeout_seconds: int = 90
    scanner_timeout_seconds: int = 90

    @property
    def cors_origins(self) -> List[str]:
        origins = {
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        }
        if self.frontend_url:
            origins.add(self.frontend_url.rstrip("/"))
        return sorted(origins)

    @property
    def effective_groq_model(self) -> str:
        return self.groq_model.strip() or "llama-3.3-70b-versatile"


@lru_cache
def get_settings() -> Settings:
    return Settings()
