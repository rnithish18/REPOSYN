"""Pydantic request and response schemas for repositories, files, symbols, and dependencies."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ConnectRepositoryRequest(BaseModel):
    repository_url: str = Field(min_length=10, max_length=500)
    branch: Optional[str] = Field(default=None, max_length=150)


class SwitchBranchRequest(BaseModel):
    branch: str = Field(min_length=1, max_length=150)


class RepositoryResponse(BaseModel):
    id: str
    repo_url: str
    name: str
    owner: str
    branch: str
    default_branch: str
    available_branches: List[str]
    commit_sha: Optional[str] = None
    description: Optional[str] = None
    source_type: str
    indexing_status: str
    index_error: Optional[str] = None
    file_count: int
    skipped_file_count: int
    total_bytes: int
    ingestion_summary: Optional[Dict[str, Any]] = None
    code_summary: Optional[Dict[str, Any]] = None
    last_indexed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class RepositoryListResponse(BaseModel):
    total: int
    skip: int
    limit: int
    items: List[RepositoryResponse]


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
    symbols_summary: Optional[Dict[str, Any]] = None
    indexed_at: datetime


class RepoFileListResponse(BaseModel):
    repository_id: str
    total: int
    items: List[RepoFileSummary]


class RepoFileContentResponse(BaseModel):
    id: str
    repository_id: str
    file_path: str
    language: str
    size_bytes: int
    line_count: int
    content_hash: str
    content: str
    symbols: Optional[Dict[str, Any]] = None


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
    symbol_imported: Optional[str] = None
    is_cycle: bool


class DependencyGraphResponse(BaseModel):
    repository_id: str
    nodes: List[DependencyNodeOut]
    edges: List[DependencyEdgeOut]
    cycles: List[List[str]]
    external_packages: List[Dict[str, Any]]
    metrics: Dict[str, Any]


class SymbolSearchEntry(BaseModel):
    file_path: str
    language: str
    kind: str
    name: str
    line_start: int
    line_end: int
    complexity: Optional[int] = None
    args: List[str] = Field(default_factory=list)


class SymbolSearchResponse(BaseModel):
    repository_id: str
    total: int
    items: List[SymbolSearchEntry]
