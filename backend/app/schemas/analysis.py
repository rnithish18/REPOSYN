"""Pydantic request and response schemas for analysis jobs, agent runs, and findings."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class AnalysisOptions(BaseModel):
    bug_detection: bool = True
    security_analysis: bool = True
    code_review: bool = True
    test_generation: bool = True


class StartAnalysisRequest(BaseModel):
    branch: Optional[str] = Field(default=None, max_length=150)
    options: AnalysisOptions = Field(default_factory=AnalysisOptions)


class StartAnalysisResponse(BaseModel):
    job_id: str
    repository_id: str
    status: str
    message: str


class AgentRunOut(BaseModel):
    id: str
    agent_name: str
    status: str
    current_activity: str
    progress_pct: int
    provider_mode: str
    model_used: Optional[str] = None
    result_json: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    duration_ms: Optional[int] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class AnalysisJobResponse(BaseModel):
    id: str
    repo_id: str
    status: str
    options: Dict[str, Any]
    provider_used: str
    model_used: Optional[str] = None
    progress_pct: int
    current_stage: str
    summary: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    cancel_requested: bool
    agent_runs: List[AgentRunOut] = Field(default_factory=list)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime


class AnalysisJobListResponse(BaseModel):
    repository_id: str
    total: int
    items: List[AnalysisJobResponse]


class FindingOut(BaseModel):
    id: str
    job_id: str
    repo_id: str
    agent_name: str
    type: str
    category: str
    severity: str
    title: str
    description: str
    file_path: str
    line_start: Optional[int] = None
    line_end: Optional[int] = None
    evidence: str
    reproduction_scenario: Optional[str] = None
    recommendation: str
    scanner_source: str
    rule_id: Optional[str] = None
    confidence: float
    status: str
    created_at: datetime


class FindingListResponse(BaseModel):
    job_id: str
    total: int
    skip: int
    limit: int
    items: List[FindingOut]


class UpdateFindingStatusRequest(BaseModel):
    status: Literal[
        "new",
        "needs_review",
        "confirmed",
        "false_positive",
        "resolved",
        "accepted_risk",
    ]


class TestSuggestionOut(BaseModel):
    id: str
    repo_id: str
    job_id: Optional[str] = None
    finding_id: Optional[str] = None
    file_path: str
    function_name: str
    framework: str
    language: str
    test_code: str
    test_plan: Dict[str, Any]
    edge_cases: List[str]
    validation_status: str
    validation_error: Optional[str] = None
    created_at: datetime


class TestSuggestionListResponse(BaseModel):
    job_id: str
    total: int
    items: List[TestSuggestionOut]
