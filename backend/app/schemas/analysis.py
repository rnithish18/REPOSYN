"""Pydantic request and response schemas for analysis jobs, agent runs, and findings."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class AnalysisOptions(BaseModel):
    bug_detection: bool = True
    security_analysis: bool = True
    code_review: bool = True
    test_generation: bool = True


class StartAnalysisRequest(BaseModel):
    branch: str | None = Field(default=None, max_length=150)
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
    model_used: str | None = None
    result_json: dict[str, Any] | None = None
    error_message: str | None = None
    duration_ms: int | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None


class AnalysisJobResponse(BaseModel):
    id: str
    repo_id: str
    status: str
    options: dict[str, Any]
    provider_used: str
    model_used: str | None = None
    progress_pct: int
    current_stage: str
    summary: dict[str, Any] | None = None
    error_message: str | None = None
    cancel_requested: bool
    agent_runs: list[AgentRunOut] = Field(default_factory=list)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class AnalysisJobListResponse(BaseModel):
    repository_id: str
    total: int
    items: list[AnalysisJobResponse]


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
    line_start: int | None = None
    line_end: int | None = None
    evidence: str
    reproduction_scenario: str | None = None
    recommendation: str
    scanner_source: str
    rule_id: str | None = None
    confidence: float
    status: str
    created_at: datetime


class FindingListResponse(BaseModel):
    job_id: str
    total: int
    skip: int
    limit: int
    items: list[FindingOut]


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
    job_id: str | None = None
    finding_id: str | None = None
    file_path: str
    function_name: str
    framework: str
    language: str
    test_code: str
    test_plan: dict[str, Any]
    edge_cases: list[str]
    validation_status: str
    validation_error: str | None = None
    created_at: datetime


class TestSuggestionListResponse(BaseModel):
    job_id: str
    total: int
    items: list[TestSuggestionOut]


class GenerateTestsRequest(BaseModel):
    file_path: str | None = Field(default=None, max_length=1000)
    function_name: str | None = Field(default=None, max_length=255)


class CodeReviewResponse(BaseModel):
    job_id: str
    summary: str
    total_recommendations: int
    recommendations: list[FindingOut]


class ArchitectureResponse(BaseModel):
    repository_id: str
    owner: str
    name: str
    branch: str
    architecture: dict[str, Any]
    code_summary: dict[str, Any]
    dependency_summary: dict[str, Any]


class AnalyticsSummaryResponse(BaseModel):
    total_repositories: int
    indexed_repositories: int
    total_indexed_files: int
    total_jobs: int
    completed_jobs: int
    total_findings: int
    open_bug_findings: int
    security_findings: int
    code_review_findings: int
    test_suggestions_count: int
    severity_breakdown: dict[str, int]
    category_breakdown: dict[str, int]
    recent_jobs: list[dict[str, Any]]


class EvidenceTrailItem(BaseModel):
    finding_id: str
    file_path: str
    commit_sha: str
    commit_valid: bool
    file_exists: bool
    line_start: int | None = None
    line_end: int | None = None
    total_lines: int
    line_valid: bool
    evidence_status: Literal[
        "verified",
        "partial_line_mismatch",
        "missing_file",
        "no_line_info",
    ]
    source_excerpt: str
    verification_notes: str


class EvidenceTrailResponse(BaseModel):
    job_id: str
    repository_id: str
    commit_sha: str
    total_checked: int
    verified_count: int
    mismatch_count: int
    no_line_count: int
    items: list[EvidenceTrailItem]


class ProofModeResponse(BaseModel):
    finding_id: str
    status: Literal[
        "reproduced",
        "not_reproduced",
        "sandbox_unavailable",
        "execution_error",
    ]
    confirmed_bug: bool
    framework: str
    test_code: str
    syntax_status: str
    syntax_error: str | None = None
    container_isolated: bool
    container_constraints: list[str]
    exit_code: int | None = None
    output: str


class FixPreviewResponse(BaseModel):
    finding_id: str
    patched_file_path: str
    patch_diff: str
    before_code: str = ""
    after_code: str = ""
    verification_status: Literal["Verified", "Unverified"]
    verification_label: str = "Unverified"
    provider_used: str
    model_used: str
    container_isolated: bool
    test_output: str
    error: str | None = None


class ScanComparisonFinding(BaseModel):
    id: str
    type: str
    severity: str
    title: str
    file_path: str
    line_start: int | None = None
    scanner_source: str
    rule_id: str | None = None
    status: str


class ScanComparisonResponse(BaseModel):
    repository_id: str
    comparable: bool = True
    message: str | None = None
    base_job_id: str | None = None
    target_job_id: str | None = None
    base_created_at: datetime | None = None
    target_created_at: datetime | None = None
    base_total: int | None = None
    target_total: int | None = None
    new_count: int | None = None
    resolved_count: int | None = None
    unchanged_count: int | None = None
    new_findings: list[ScanComparisonFinding] = Field(default_factory=list)
    resolved_findings: list[ScanComparisonFinding] = Field(default_factory=list)
    unchanged_findings: list[ScanComparisonFinding] = Field(default_factory=list)


class HealthScoreBreakdown(BaseModel):
    severity_penalty: float
    complexity_penalty: float
    coverage_gap_penalty: float
    open_findings: int
    complex_functions: int
    total_functions: int
    test_suggestions: int


class HealthTrendPoint(BaseModel):
    job_id: str
    created_at: datetime
    status: str
    score: float
    open_findings: int
    severity_penalty: float
    complexity_penalty: float
    coverage_gap_penalty: float


class RepositoryHealthResponse(BaseModel):
    repository_id: str
    scan_count: int
    current_score: float | None = None
    formula: str
    breakdown: HealthScoreBreakdown | None = None
    trend: list[HealthTrendPoint]


class DependencyVulnerabilityItem(BaseModel):
    package: str
    version: str
    advisory_id: str
    fixed_version: str
    severity: str
    file_path: str
    scanner_source: str


class DependencyScanResponse(BaseModel):
    job_id: str
    pip_audit_status: str
    npm_audit_status: str
    container_isolated: bool
    findings_added: int
    notices: list[str]
    vulnerabilities: list[DependencyVulnerabilityItem]


class PullRequestReviewRequest(BaseModel):
    pr_url: str = Field(min_length=10, max_length=500)
    preferred_provider: str = Field(default="auto", pattern="^(auto|groq|ollama)$")
    preferred_model: str | None = Field(default=None, max_length=120)


class PullRequestChangedFile(BaseModel):
    file_path: str
    status: str
    additions: int
    deletions: int
    patch_preview: str


class PullRequestFindingOut(BaseModel):
    agent: str
    type: str
    category: str
    severity: str
    title: str
    description: str
    file_path: str
    line_start: int | None = None
    line_end: int | None = None
    in_diff_hunk: bool
    evidence: str
    recommendation: str
    scanner_source: str
    rule_id: str | None = None


class PullRequestReviewSummary(BaseModel):
    overview: str
    risk_level: Literal["low", "medium", "high", "critical"]
    changed_files_count: int
    additions_total: int
    deletions_total: int
    in_diff_hunk_count: int
    severity_counts: dict[str, int]
    highlights: list[str]


class PullRequestReviewResponse(BaseModel):
    owner: str
    name: str
    pr_number: int
    title: str
    html_url: str
    state: str
    base_ref: str
    head_ref: str
    head_sha: str
    review_summary: PullRequestReviewSummary
    changed_files: list[PullRequestChangedFile]
    agent_summaries: list[dict[str, Any]]
    findings: list[PullRequestFindingOut]
    existing_findings: list[PullRequestFindingOut] = Field(default_factory=list)


class CommitTimelineEntry(BaseModel):
    sha: str
    message: str
    author: str
    committed_at: str
    files_changed: int


class MostChangedFileItem(BaseModel):
    file_path: str
    commit_touches: int
    total_changes: int


class RecurringFindingFileItem(BaseModel):
    file_path: str
    scan_occurrences: int
    total_findings: int
    top_category: str


class EvolutionTimelineResponse(BaseModel):
    repository_id: str
    branch: str
    scan_count: int
    commits: list[CommitTimelineEntry]
    most_changed_files: list[MostChangedFileItem]
    recurring_finding_files: list[RecurringFindingFileItem]
    github_notice: str | None = None


class ArchitectureDiagramNode(BaseModel):
    id: str
    label: str
    layer: Literal["frontend", "backend", "database", "services"]
    file_count: int
    sample_files: list[str]
    x: int
    y: int


class ArchitectureDiagramEdge(BaseModel):
    id: str
    source: str
    target: str
    relation: str
    uncertain: bool
    evidence: str


class ArchitectureDiagramResponse(BaseModel):
    repository_id: str
    repository: str
    total_files_scanned: int
    nodes: list[ArchitectureDiagramNode]
    edges: list[ArchitectureDiagramEdge]


class RepoMindCitation(BaseModel):
    file_path: str
    line_start: int
    line_end: int
    language: str


class RepoMindDocsResponse(BaseModel):
    repository_id: str
    markdown: str
    citations: list[RepoMindCitation]
    provider_used: str
    model_used: str


class ExplainFunctionRequest(BaseModel):
    file_path: str = Field(min_length=1, max_length=1000)
    function_name: str = Field(min_length=1, max_length=255)


class ExplainFunctionResponse(BaseModel):
    found: bool
    file_path: str
    function_name: str
    line_start: int
    line_end: int
    explanation: str
    provider_used: str
    model_used: str


class CoverageGapItem(BaseModel):
    file_path: str
    function_name: str
    language: str
    line_start: int
    complexity: int


class CoverageGapResponse(BaseModel):
    repository_id: str
    total_functions: int
    covered_functions: int
    uncovered_count: int
    gaps: list[CoverageGapItem]


class TestSandboxRunResponse(BaseModel):
    test_id: str
    status: str
    passed: bool
    container_isolated: bool
    exit_code: int | None = None
    output: str


class AttackSimulatorRequest(BaseModel):
    targets: list[str] | None = None


class AttackSimulationItem(BaseModel):
    id: str
    category: str
    risk_level: str
    title: str
    reproduced: bool
    evidence: str
    recommended_fix: str


class AttackSimulationResponse(BaseModel):
    status: str
    container_isolated: bool
    container_constraints: list[str]
    scenarios: list[AttackSimulationItem]
    error: str | None = None

