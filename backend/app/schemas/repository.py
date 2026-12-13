"""Pydantic request and response schemas for repositories, files, symbols, and dependencies."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ConnectRepositoryRequest(BaseModel):
    repository_url: str = Field(min_length=10, max_length=500)
    branch: str | None = Field(default=None, max_length=150)


class SwitchBranchRequest(BaseModel):
    branch: str = Field(min_length=1, max_length=150)


class RepositoryResponse(BaseModel):
    id: str
    repo_url: str
    name: str
    owner: str
    branch: str
    default_branch: str
    available_branches: list[str]
    commit_sha: str | None = None
    description: str | None = None
    source_type: str
    indexing_status: str
    index_error: str | None = None
    file_count: int
    skipped_file_count: int
    total_bytes: int
    ingestion_summary: dict[str, Any] | None = None
    code_summary: dict[str, Any] | None = None
    last_indexed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class RepositoryListResponse(BaseModel):
    total: int
    skip: int
    limit: int
    items: list[RepositoryResponse]


class IndexJobAcceptedResponse(BaseModel):
    repository_id: str
    status: str
    message: str


class RepoFileSummary(BaseModel):
    id: str
    file_path: str
    language: str
    size_bytes: int
    line_count: int
    content_hash: str
    symbols_summary: dict[str, Any] | None = None
    indexed_at: datetime


class RepoFileListResponse(BaseModel):
    repository_id: str
    total: int
    items: list[RepoFileSummary]


class RepoFileContentResponse(BaseModel):
    id: str
    repository_id: str
    file_path: str
    language: str
    size_bytes: int
    line_count: int
    content_hash: str
    content: str
    symbols: dict[str, Any] | None = None


class DependencyNodeOut(BaseModel):
    id: str
    language: str
    in_degree: int
    out_degree: int


class DependencyEdgeOut(BaseModel):
    id: str
    source_file: str
    target_file: str
    relation: str
    symbol_imported: str | None = None
    is_cycle: bool


class DependencyGraphResponse(BaseModel):
    repository_id: str
    nodes: list[DependencyNodeOut]
    edges: list[DependencyEdgeOut]
    cycles: list[list[str]]
    external_packages: list[dict[str, Any]]
    metrics: dict[str, Any]


class SymbolSearchEntry(BaseModel):
    file_path: str
    language: str
    kind: str
    name: str
    line_start: int
    line_end: int
    complexity: int | None = None
    args: list[str] = Field(default_factory=list)


class SymbolSearchResponse(BaseModel):
    repository_id: str
    total: int
    items: list[SymbolSearchEntry]


class BlastRadiusNodeOut(BaseModel):
    id: str
    label: str
    file_path: str
    symbol_name: str | None = None
    language: str
    hop: int
    is_target: bool
    caller_count: int = 0


class BlastRadiusEdgeOut(BaseModel):
    source: str
    target: str
    relation: str
    hop: int


class BlastRadiusResponse(BaseModel):
    repository_id: str
    target_file: str
    symbol_name: str | None = None
    max_depth: int
    nodes: list[BlastRadiusNodeOut]
    edges: list[BlastRadiusEdgeOut]
    impacted_files: list[dict[str, Any]]
    impacted_symbols: list[dict[str, Any]]
    metrics: dict[str, Any]
