"""Typed shared LangGraph state and Pydantic schemas for all five REPOSYN agents."""

from __future__ import annotations

import operator
from typing import Annotated, Any, Literal, TypedDict

from pydantic import BaseModel, Field, field_validator

SeverityLevel = Literal["critical", "high", "medium", "low", "info"]
FindingType = Literal["bug", "security", "code_review", "parser_warning"]
VerificationStatus = Literal[
    "new",
    "needs_review",
    "confirmed",
    "false_positive",
    "resolved",
    "accepted_risk",
]


class AgentFindingItem(BaseModel):
    agent: str
    type: FindingType
    category: str
    severity: SeverityLevel = "medium"
    title: str = Field(min_length=3, max_length=290)
    description: str
    file_path: str
    line_start: int | None = Field(default=None, ge=1)
    line_end: int | None = Field(default=None, ge=1)
    evidence: str = ""
    reproduction_scenario: str | None = None
    recommendation: str = ""
    scanner_source: str = "agent"
    rule_id: str | None = None
    confidence: float = Field(default=0.6, ge=0.0, le=1.0)
    verification_status: VerificationStatus = "needs_review"

    @field_validator("severity", mode="before")
    @classmethod
    def normalize_severity(cls, v: Any) -> str:
        s = str(v or "medium").strip().lower()
        return s if s in {"critical", "high", "medium", "low", "info"} else "medium"


class AgentGeneratedTestItem(BaseModel):
    file_path: str
    function_name: str
    framework: Literal["pytest", "vitest", "jest"] = "pytest"
    language: Literal["python", "javascript", "typescript"] = "python"
    test_code: str
    test_plan: dict[str, Any] = Field(default_factory=dict)
    edge_cases: list[str] = Field(default_factory=list)
    validation_status: Literal["syntax_valid", "syntax_invalid", "not_checked"] = "not_checked"
    validation_error: str | None = None


class RepositoryIntelligenceResult(BaseModel):
    overview: str
    architecture_summary: str
    entry_points: list[str] = Field(default_factory=list)
    module_descriptions: list[dict[str, str]] = Field(default_factory=list)
    key_dependencies: list[str] = Field(default_factory=list)
    evidence_references: list[str] = Field(default_factory=list)


class AgentExecutionSummary(BaseModel):
    agent_name: str
    status: Literal[
        "completed",
        "completed_with_warnings",
        "failed",
        "skipped",
        "cancelled",
    ]
    provider_mode: str = "deterministic_only"
    model_used: str | None = None
    duration_ms: int = 0
    summary_text: str = ""
    metrics: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = None


class OrchestratorState(TypedDict, total=False):
    job_id: str
    repo_id: str
    user_id: str
    preferred_provider: str
    preferred_model: str | None
    options: dict[str, bool]
    repo_metadata: dict[str, Any]
    files: list[dict[str, Any]]
    dependency_edges: list[dict[str, Any]]
    static_signals: list[dict[str, Any]]
    scanner_metadata: dict[str, Any]
    architecture_report: dict[str, Any]
    cancelled: bool
    findings: Annotated[list[dict[str, Any]], operator.add]
    test_suggestions: Annotated[list[dict[str, Any]], operator.add]
    agent_summaries: Annotated[list[dict[str, Any]], operator.add]
    warnings: Annotated[list[str], operator.add]
