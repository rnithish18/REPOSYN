"""Pydantic schemas for VS Code extension integration endpoints."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class VSCodeFileRequest(BaseModel):
    file_path: str = Field(min_length=1, max_length=1000)
    language: str | None = Field(default=None, max_length=40)
    content: str = Field(min_length=1, max_length=250_000)
    selection: str | None = Field(default=None, max_length=40_000)
    line_start: int | None = Field(default=None, ge=1)
    line_end: int | None = Field(default=None, ge=1)


class VSCodeFileAnalysisResponse(BaseModel):
    file_path: str
    language: str
    symbols: dict[str, Any] | None = None
    findings: list[dict[str, Any]] = Field(default_factory=list)
    summary: str
    provider_used: str = "deterministic_only"


class VSCodeExplainResponse(BaseModel):
    file_path: str
    language: str
    explanation: str
    symbols: dict[str, Any] | None = None
    provider_used: str
    model_used: str | None = None


class VSCodeTestsResponse(BaseModel):
    file_path: str
    language: str
    tests: list[dict[str, Any]]
    provider_used: str


class VSCodeWorkspaceFile(BaseModel):
    file_path: str = Field(min_length=1, max_length=1000)
    content: str = Field(max_length=250_000)


class VSCodeWorkspaceAnalyzeRequest(BaseModel):
    workspace_name: str = Field(min_length=1, max_length=200)
    consent_confirmed: bool = False
    files: list[VSCodeWorkspaceFile] = Field(min_length=1, max_length=250)


class VSCodeWorkspaceAnalyzeResponse(BaseModel):
    repository_id: str
    job_id: str
    status: str
    files_indexed: int
    files_skipped: int
    message: str
