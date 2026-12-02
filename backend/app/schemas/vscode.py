"""Pydantic schemas for VS Code extension integration endpoints."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class VSCodeFileRequest(BaseModel):
    file_path: str = Field(min_length=1, max_length=1000)
    language: Optional[str] = Field(default=None, max_length=40)
    content: str = Field(min_length=1, max_length=250_000)
    selection: Optional[str] = Field(default=None, max_length=40_000)
    line_start: Optional[int] = Field(default=None, ge=1)
    line_end: Optional[int] = Field(default=None, ge=1)


class VSCodeFileAnalysisResponse(BaseModel):
    file_path: str
    language: str
    symbols: Optional[Dict[str, Any]] = None
    findings: List[Dict[str, Any]] = Field(default_factory=list)
    summary: str
    provider_used: str = "deterministic_only"


class VSCodeExplainResponse(BaseModel):
    file_path: str
    language: str
    explanation: str
    symbols: Optional[Dict[str, Any]] = None
    provider_used: str
    model_used: Optional[str] = None


class VSCodeTestsResponse(BaseModel):
    file_path: str
    language: str
    tests: List[Dict[str, Any]]
    provider_used: str


class VSCodeWorkspaceFile(BaseModel):
    file_path: str = Field(min_length=1, max_length=1000)
    content: str = Field(max_length=250_000)


class VSCodeWorkspaceAnalyzeRequest(BaseModel):
    workspace_name: str = Field(min_length=1, max_length=200)
    consent_confirmed: bool = False
    files: List[VSCodeWorkspaceFile] = Field(min_length=1, max_length=250)


class VSCodeWorkspaceAnalyzeResponse(BaseModel):
    repository_id: str
    job_id: str
    status: str
    files_indexed: int
    files_skipped: int
    message: str
