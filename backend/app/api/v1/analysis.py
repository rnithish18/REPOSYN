"""Analysis job orchestration, agent runs, findings, code review, test gen, reports, and analytics."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Response,
    status,
)
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.orchestrator import AGENT_NAMES, run_analysis_job_sync
from app.agents.prompts import (
    TEST_ARCHITECT_SYSTEM,
    extract_json_object,
    wrap_untrusted_files,
)
from app.agents.review_agent import run_code_review_agent
from app.agents.state import AgentGeneratedTestItem
from app.agents.test_agent import (
    _build_deterministic_js_test,
    _build_deterministic_python_test,
    select_testable_targets,
)
from app.analysis.evidence_trail import build_evidence_trail_for_job
from app.api.deps import get_current_user, get_owned_repository
from app.database.session import get_db
from app.models import (
    AgentRun,
    AnalysisJob,
    Finding,
    RepoFile,
    Repository,
    TestSuggestion,
    User,
)
from app.schemas.analysis import (
    AgentRunOut,
    AnalysisJobListResponse,
    AnalysisJobResponse,
    AnalyticsSummaryResponse,
    ArchitectureDiagramResponse,
    ArchitectureResponse,
    AttackSimulationResponse,
    AttackSimulatorRequest,
    CodeReviewResponse,
    CoverageGapResponse,
    DependencyScanResponse,
    DependencyVulnerabilityItem,
    EvidenceTrailResponse,
    EvolutionTimelineResponse,
    ExplainFunctionRequest,
    ExplainFunctionResponse,
    FindingListResponse,
    FindingOut,
    FixPreviewResponse,
    GenerateTestsRequest,
    ProofModeResponse,
    PullRequestReviewRequest,
    PullRequestReviewResponse,
    RepoMindDocsResponse,
    RepositoryHealthResponse,
    ScanComparisonResponse,
    StartAnalysisRequest,
    StartAnalysisResponse,
    TestSandboxRunResponse,
    TestSuggestionListResponse,
    TestSuggestionOut,
    UpdateFindingStatusRequest,
)
from app.services.architecture_diagram import build_architecture_diagram
from app.services.attack_simulator import run_security_attack_simulator
from app.services.dependency_audit import run_dependency_vulnerability_scan
from app.services.fix_preview import generate_and_verify_fix_preview
from app.services.health_and_compare import (
    compare_analysis_jobs,
    compute_evolution_timeline,
    compute_repository_health_score,
)
from app.services.llm_provider import LLMProvider
from app.services.pr_review import review_github_pull_request
from app.services.proof_mode import run_proof_mode_for_finding
from app.services.repomind import (
    explain_repository_function,
    generate_grounded_documentation,
)
from app.services.report_service import build_repository_report, render_report_markdown
from app.services.test_pro import (
    detect_coverage_gaps,
    generate_regression_test_for_bug,
    run_generated_test_in_sandbox,
)
from app.services.test_validation import validate_generated_test_syntax

router = APIRouter(tags=["Analysis & Agents"])


def _get_owned_job(job_id: str, user: User, db: Session) -> AnalysisJob:
    job = db.get(AnalysisJob, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "JOB_NOT_FOUND", "message": "Analysis job not found."},
        )
    if job.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "JOB_FORBIDDEN", "message": "You do not have access to this job."},
        )
    return job


def _to_finding_out(row: Finding) -> FindingOut:
    return FindingOut(
        id=row.id,
        job_id=row.job_id,
        repo_id=row.repo_id,
        agent_name=row.agent_name,
        type=row.type,
        category=row.category,
        severity=row.severity,
        title=row.title,
        description=row.description,
        file_path=row.file_path,
        line_start=row.line_start,
        line_end=row.line_end,
        evidence=row.evidence,
        reproduction_scenario=row.reproduction_scenario,
        recommendation=row.recommendation,
        scanner_source=row.scanner_source,
        rule_id=row.rule_id,
        confidence=row.confidence,
        status=row.status,
        created_at=row.created_at,
    )


def _to_test_out(r: TestSuggestion) -> TestSuggestionOut:
    return TestSuggestionOut(
        id=r.id,
        repo_id=r.repo_id,
        job_id=r.job_id,
        finding_id=r.finding_id,
        file_path=r.file_path,
        function_name=r.function_name,
        framework=r.framework,
        language=r.language,
        test_code=r.test_code,
        test_plan=r.test_plan_json or {},
        edge_cases=r.edge_cases_json or [],
        validation_status=r.validation_status,
        validation_error=r.validation_error,
        created_at=r.created_at,
    )


def _to_job_response(job: AnalysisJob, db: Session) -> AnalysisJobResponse:
    runs = db.scalars(
        select(AgentRun).where(AgentRun.job_id == job.id).order_by(AgentRun.created_at.asc())
    ).all()
    order_index = {name: idx for idx, name in enumerate(AGENT_NAMES)}
    runs_sorted = sorted(runs, key=lambda r: order_index.get(r.agent_name, 99))

    return AnalysisJobResponse(
        id=job.id,
        repo_id=job.repo_id,
        status=job.status,
        options=job.options_json or {},
        provider_used=job.provider_used,
        model_used=job.model_used,
        progress_pct=job.progress_pct,
        current_stage=job.current_stage,
        summary=job.summary_json,
        error_message=job.error_message,
        cancel_requested=job.cancel_requested,
        agent_runs=[
            AgentRunOut(
                id=r.id,
                agent_name=r.agent_name,
                status=r.status,
                current_activity=r.current_activity,
                progress_pct=r.progress_pct,
                provider_mode=r.provider_mode,
                model_used=r.model_used,
                result_json=r.result_json,
                error_message=r.error_message,
                duration_ms=r.duration_ms,
                started_at=r.started_at,
                completed_at=r.completed_at,
            )
            for r in runs_sorted
        ],
        started_at=job.started_at,
        completed_at=job.completed_at,
        created_at=job.created_at,
    )


@router.post(
    "/repositories/{repo_id}/analyze",
    response_model=StartAnalysisResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_repository_analysis(
    background_tasks: BackgroundTasks,
    payload: StartAnalysisRequest | None = None,
    repo: Repository = Depends(get_owned_repository),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StartAnalysisResponse:
    """Queue a LangGraph five-agent analysis job for an indexed repository."""
    payload = payload or StartAnalysisRequest()
    if repo.indexing_status != "indexed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "REPO_NOT_INDEXED",
                "message": "Please index the repository before starting an AI analysis.",
            },
        )

    options_dict = payload.options.model_dump()
    job = AnalysisJob(
        repo_id=repo.id,
        user_id=user.id,
        status="queued",
        options_json=options_dict,
        provider_used="deterministic_only",
        progress_pct=0,
        current_stage="queued",
    )
    db.add(job)
    db.flush()

    for agent_name in AGENT_NAMES:
        db.add(
            AgentRun(
                job_id=job.id,
                agent_name=agent_name,
                status="queued",
                current_activity="Queued for execution",
                progress_pct=0,
            )
        )
    db.commit()
    db.refresh(job)

    background_tasks.add_task(run_analysis_job_sync, job.id, repo.id, user.id, options_dict)

    return StartAnalysisResponse(
        job_id=job.id,
        repository_id=repo.id,
        status="queued",
        message="Multi-agent repository analysis has started.",
    )


@router.get("/repositories/{repo_id}/jobs", response_model=AnalysisJobListResponse)
def list_repository_jobs(
    repo: Repository = Depends(get_owned_repository),
    db: Session = Depends(get_db),
) -> AnalysisJobListResponse:
    """List analysis jobs for an owned repository, newest first."""
    jobs = db.scalars(
        select(AnalysisJob)
        .where(AnalysisJob.repo_id == repo.id)
        .order_by(AnalysisJob.created_at.desc())
        .limit(25)
    ).all()
    return AnalysisJobListResponse(
        repository_id=repo.id,
        total=len(jobs),
        items=[_to_job_response(j, db) for j in jobs],
    )


@router.get("/analysis/{job_id}", response_model=AnalysisJobResponse)
def get_analysis_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisJobResponse:
    """Return status, progress, summary, and per-agent run records for an analysis job."""
    job = _get_owned_job(job_id, user, db)
    return _to_job_response(job, db)


@router.post("/analysis/{job_id}/cancel", response_model=AnalysisJobResponse)
def cancel_analysis_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisJobResponse:
    """Request cancellation of a queued or running analysis job."""
    job = _get_owned_job(job_id, user, db)
    if job.status in ("completed", "completed_with_warnings", "failed", "cancelled"):
        return _to_job_response(job, db)
    job.cancel_requested = True
    if job.status == "queued":
        job.status = "cancelled"
        job.current_stage = "cancelled"
    db.add(job)
    db.commit()
    db.refresh(job)
    return _to_job_response(job, db)


@router.get("/analysis/{job_id}/findings", response_model=FindingListResponse)
def list_job_findings(
    job_id: str,
    finding_type: str | None = Query(default=None, alias="type"),
    severity: str | None = Query(default=None),
    file_path: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FindingListResponse:
    """Fetch paginated, filterable findings for a specific analysis job."""
    _get_owned_job(job_id, user, db)

    stmt = select(Finding).where(Finding.job_id == job_id)
    count_stmt = select(func.count(Finding.id)).where(Finding.job_id == job_id)

    if finding_type:
        stmt = stmt.where(Finding.type == finding_type.strip())
        count_stmt = count_stmt.where(Finding.type == finding_type.strip())
    if severity:
        stmt = stmt.where(Finding.severity == severity.strip().lower())
        count_stmt = count_stmt.where(Finding.severity == severity.strip().lower())
    if file_path:
        pattern = f"%{file_path.strip()}%"
        stmt = stmt.where(Finding.file_path.ilike(pattern))
        count_stmt = count_stmt.where(Finding.file_path.ilike(pattern))
    if status_filter:
        stmt = stmt.where(Finding.status == status_filter.strip())
        count_stmt = count_stmt.where(Finding.status == status_filter.strip())

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(Finding.created_at.asc()).offset(skip).limit(limit)
    ).all()

    return FindingListResponse(
        job_id=job_id,
        total=int(total),
        skip=skip,
        limit=limit,
        items=[_to_finding_out(row) for row in rows],
    )


@router.patch("/findings/{finding_id}", response_model=FindingOut)
def update_finding_status(
    finding_id: str,
    payload: UpdateFindingStatusRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FindingOut:
    """Update human verification status for a finding owned by the signed-in user."""
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FINDING_NOT_FOUND", "message": "Finding not found."},
        )
    _get_owned_job(finding.job_id, user, db)
    finding.status = payload.status
    db.add(finding)
    db.commit()
    db.refresh(finding)
    return _to_finding_out(finding)


@router.get("/analysis/{job_id}/evidence-trail", response_model=EvidenceTrailResponse)
def verify_job_evidence_trail(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EvidenceTrailResponse:
    """Validate every finding's commit, file existence, and line bounds against indexed source."""
    job = _get_owned_job(job_id, user, db)
    repo = db.get(Repository, job.repo_id)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "REPOSITORY_NOT_FOUND", "message": "Repository not found."},
        )
    findings = db.scalars(
        select(Finding).where(Finding.job_id == job.id).order_by(Finding.created_at.asc())
    ).all()
    repo_files = db.scalars(select(RepoFile).where(RepoFile.repo_id == repo.id)).all()
    trail = build_evidence_trail_for_job(list(findings), repo, list(repo_files))
    return EvidenceTrailResponse(job_id=job.id, **trail)


@router.post(
    "/analysis/{job_id}/findings/{finding_id}/prove",
    response_model=ProofModeResponse,
)
def prove_finding_in_sandbox(
    job_id: str,
    finding_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProofModeResponse:
    """Generate a reproducing test and run it ONLY inside an isolated --network=none container."""
    job = _get_owned_job(job_id, user, db)
    finding = db.get(Finding, finding_id)
    if finding is None or finding.job_id != job.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FINDING_NOT_FOUND", "message": "Finding not found for this job."},
        )
    repo_files = db.scalars(select(RepoFile).where(RepoFile.repo_id == job.repo_id)).all()
    result = run_proof_mode_for_finding(finding, list(repo_files))
    if result["confirmed_bug"]:
        finding.status = "confirmed"
        db.add(finding)
        db.commit()
    return ProofModeResponse(**result)


@router.post(
    "/analysis/{job_id}/findings/{finding_id}/fix-preview",
    response_model=FixPreviewResponse,
)
async def generate_bug_fix_preview(
    job_id: str,
    finding_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FixPreviewResponse:
    """Generate a unified-diff patch with the LLM and verify it in Docker Proof Mode without applying it."""
    job = _get_owned_job(job_id, user, db)
    finding = db.get(Finding, finding_id)
    if finding is None or finding.job_id != job.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FINDING_NOT_FOUND", "message": "Finding not found for this job."},
        )
    if finding.type != "bug":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "NOT_A_BUG_FINDING", "message": "Fix preview is only available for bug findings."},
        )
    repo_files = db.scalars(select(RepoFile).where(RepoFile.repo_id == job.repo_id)).all()
    result = await generate_and_verify_fix_preview(finding, list(repo_files))
    return FixPreviewResponse(**result)


@router.post("/analysis/{job_id}/review", response_model=CodeReviewResponse)
async def run_or_fetch_code_review(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CodeReviewResponse:
    """Run or retrieve maintainability, complexity, duplication, and style review recommendations."""
    job = _get_owned_job(job_id, user, db)
    existing = db.scalars(
        select(Finding)
        .where(Finding.job_id == job.id, Finding.type == "code_review")
        .order_by(Finding.created_at.asc())
    ).all()

    if not existing:
        file_rows = db.scalars(select(RepoFile).where(RepoFile.repo_id == job.repo_id)).all()
        files_payload = [
            {
                "file_path": f.file_path,
                "language": f.language,
                "content_text": f.content_text,
                "symbols_json": f.symbols_json,
            }
            for f in file_rows
        ]
        res = await run_code_review_agent(
            {
                "job_id": job.id,
                "repo_id": job.repo_id,
                "user_id": user.id,
                "preferred_provider": user.preferred_provider,
                "preferred_model": user.preferred_model,
                "options": {"code_review": True},
                "files": files_payload,
                "static_signals": [],
            }
        )
        review_run = db.scalar(
            select(AgentRun).where(
                AgentRun.job_id == job.id, AgentRun.agent_name == "code_review"
            )
        )
        for item in res.get("findings", []):
            db.add(
                Finding(
                    job_id=job.id,
                    repo_id=job.repo_id,
                    agent_run_id=review_run.id if review_run else None,
                    agent_name="code_review",
                    type="code_review",
                    category=item["category"],
                    severity=item["severity"],
                    title=item["title"],
                    description=item["description"],
                    file_path=item["file_path"],
                    line_start=item.get("line_start"),
                    line_end=item.get("line_end"),
                    evidence=item.get("evidence", ""),
                    recommendation=item.get("recommendation", ""),
                    scanner_source=item.get("scanner_source", "ast_review"),
                    rule_id=item.get("rule_id"),
                    confidence=float(item.get("confidence", 0.7)),
                    status="needs_review",
                )
            )
        db.commit()
        existing = db.scalars(
            select(Finding)
            .where(Finding.job_id == job.id, Finding.type == "code_review")
            .order_by(Finding.created_at.asc())
        ).all()

    review_run = db.scalar(
        select(AgentRun).where(
            AgentRun.job_id == job.id, AgentRun.agent_name == "code_review"
        )
    )
    summary_text = (
        review_run.current_activity
        if review_run and review_run.current_activity
        else f"Generated {len(existing)} maintainability and code quality recommendation(s)."
    )

    return CodeReviewResponse(
        job_id=job.id,
        summary=summary_text,
        total_recommendations=len(existing),
        recommendations=[_to_finding_out(r) for r in existing],
    )


@router.post("/analysis/{job_id}/generate-tests", response_model=TestSuggestionListResponse)
async def generate_tests_for_job(
    job_id: str,
    payload: GenerateTestsRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TestSuggestionListResponse:
    """Generate syntax-validated pytest or JavaScript unit tests for selected or top functions."""
    payload = payload or GenerateTestsRequest()
    job = _get_owned_job(job_id, user, db)
    file_rows = db.scalars(select(RepoFile).where(RepoFile.repo_id == job.repo_id)).all()

    files_payload = [
        {
            "file_path": f.file_path,
            "language": f.language,
            "content_text": f.content_text,
            "symbols_json": f.symbols_json,
        }
        for f in file_rows
    ]

    if payload.file_path:
        files_payload = [f for f in files_payload if f["file_path"] == payload.file_path]
        if not files_payload:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "FILE_NOT_FOUND", "message": "Selected file was not found in repository."},
            )

    targets = select_testable_targets(files_payload, max_targets=12)
    if payload.function_name:
        targets = [t for t in targets if t[2]["name"] == payload.function_name]
    targets = targets[:4]

    if not targets:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "NO_TESTABLE_TARGETS",
                "message": "No matching testable Python or JavaScript functions were found.",
            },
        )

    generated: list[AgentGeneratedTestItem] = []
    llm = LLMProvider()
    context = wrap_untrusted_files(files_payload, max_chars=10000)
    prompt = (
        "Generate focused unit tests for:\n"
        + "\n".join(
            f"- {fp} ({lang}): {fn['name']}({', '.join(fn.get('args', []))})"
            for fp, lang, fn in targets
        )
        + f"\n\n{context}"
    )
    llm_res = await llm.generate(
        system_prompt=TEST_ARCHITECT_SYSTEM,
        user_prompt=prompt,
        preferred_provider=user.preferred_provider,
        preferred_model=user.preferred_model,
    )
    if llm_res.used_live_llm and llm_res.content:
        parsed = extract_json_object(llm_res.content)
        if parsed and isinstance(parsed.get("tests"), list):
            for raw in parsed["tests"]:
                if not isinstance(raw, dict):
                    continue
                lang = str(raw.get("language") or targets[0][1])
                code = str(raw.get("test_code") or "")
                v_status, v_err = validate_generated_test_syntax(code, lang)
                generated.append(
                    AgentGeneratedTestItem(
                        file_path=str(raw.get("file_path") or targets[0][0]),
                        function_name=str(raw.get("function_name") or targets[0][2]["name"]),
                        framework=raw.get("framework") or ("pytest" if lang == "python" else "vitest"),
                        language=lang if lang in ("python", "javascript", "typescript") else "python",
                        test_code=code,
                        test_plan=raw.get("test_plan") or {},
                        edge_cases=[str(x) for x in (raw.get("edge_cases") or [])],
                        validation_status=v_status,
                        validation_error=v_err,
                    )
                )

    if not generated:
        for fp, lang, fn in targets:
            if lang == "python":
                generated.append(_build_deterministic_python_test(fp, fn))
            else:
                generated.append(_build_deterministic_js_test(fp, fn))

    created_rows: list[TestSuggestion] = []
    for item in generated:
        row = TestSuggestion(
            repo_id=job.repo_id,
            job_id=job.id,
            file_path=item.file_path,
            function_name=item.function_name,
            framework=item.framework,
            language=item.language,
            test_code=item.test_code,
            test_plan_json=item.test_plan,
            edge_cases_json=item.edge_cases,
            validation_status=item.validation_status,
            validation_error=item.validation_error,
        )
        db.add(row)
        created_rows.append(row)
    db.commit()
    for row in created_rows:
        db.refresh(row)

    return TestSuggestionListResponse(
        job_id=job.id,
        total=len(created_rows),
        items=[_to_test_out(r) for r in created_rows],
    )


@router.get("/analysis/{job_id}/tests", response_model=TestSuggestionListResponse)
def list_job_tests(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TestSuggestionListResponse:
    """Fetch syntax-validated unit test suggestions generated during an analysis job."""
    _get_owned_job(job_id, user, db)
    rows = db.scalars(
        select(TestSuggestion)
        .where(TestSuggestion.job_id == job_id)
        .order_by(TestSuggestion.created_at.asc())
    ).all()
    return TestSuggestionListResponse(
        job_id=job_id,
        total=len(rows),
        items=[_to_test_out(r) for r in rows],
    )


@router.get("/repositories/{repo_id}/architecture", response_model=ArchitectureResponse)
def get_repository_architecture(
    repo: Repository = Depends(get_owned_repository),
) -> ArchitectureResponse:
    """Return architecture overview, AST code summary, and NetworkX dependency summary."""
    arch = repo.architecture_json or {}
    return ArchitectureResponse(
        repository_id=repo.id,
        owner=repo.owner,
        name=repo.name,
        branch=repo.branch,
        architecture=arch.get("agent_architecture") or {},
        code_summary=arch.get("code_summary") or {},
        dependency_summary=arch.get("dependency_summary") or {},
    )


@router.get(
    "/repositories/{repo_id}/architecture-diagram",
    response_model=ArchitectureDiagramResponse,
)
def get_repository_architecture_diagram(
    repo: Repository = Depends(get_owned_repository),
    db: Session = Depends(get_db),
) -> ArchitectureDiagramResponse:
    """Build an interactive architecture diagram from detected files, imports, and config."""
    from app.models import DependencyEdge

    files = list(db.scalars(select(RepoFile).where(RepoFile.repo_id == repo.id)).all())
    edges = list(db.scalars(select(DependencyEdge).where(DependencyEdge.repo_id == repo.id)).all())
    return ArchitectureDiagramResponse(**build_architecture_diagram(repo, files, edges))


@router.get("/repositories/{repo_id}/report")
def get_repository_report(
    format: str = Query(default="json", pattern="^(json|markdown)$"),
    job_id: str | None = Query(default=None),
    repo: Repository = Depends(get_owned_repository),
    db: Session = Depends(get_db),
) -> Response:
    """Retrieve or export a complete JSON or Markdown repository intelligence report."""
    job: AnalysisJob | None = None
    if job_id:
        job = db.get(AnalysisJob, job_id)
        if job is None or job.repo_id != repo.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "JOB_NOT_FOUND", "message": "Analysis job not found for repository."},
            )

    report = build_repository_report(repo, db, job=job)
    if format == "markdown":
        md = render_report_markdown(report)
        return Response(
            content=md,
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{repo.owner}-{repo.name}-report.md"'
            },
        )
    return JSONResponse(content=report)


@router.get("/analytics/summary", response_model=AnalyticsSummaryResponse)
def get_analytics_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalyticsSummaryResponse:
    """Aggregate real persisted metrics across the signed-in user's repositories and jobs."""
    repos = db.scalars(select(Repository).where(Repository.user_id == user.id)).all()
    repo_map = {r.id: f"{r.owner}/{r.name}" for r in repos}
    jobs = db.scalars(
        select(AnalysisJob)
        .where(AnalysisJob.user_id == user.id)
        .order_by(AnalysisJob.created_at.desc())
    ).all()
    job_ids = [j.id for j in jobs]

    findings: list[Finding] = []
    tests_count = 0
    if job_ids:
        findings = list(
            db.scalars(select(Finding).where(Finding.job_id.in_(job_ids))).all()
        )
        tests_count = int(
            db.scalar(
                select(func.count(TestSuggestion.id)).where(TestSuggestion.job_id.in_(job_ids))
            )
            or 0
        )

    sev_breakdown: dict[str, int] = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
    cat_breakdown: dict[str, int] = {}
    open_bugs = 0
    sec_count = 0
    rev_count = 0

    for f in findings:
        sev_breakdown[f.severity] = sev_breakdown.get(f.severity, 0) + 1
        cat_breakdown[f.category] = cat_breakdown.get(f.category, 0) + 1
        if f.type in ("bug", "parser_warning") and f.status not in ("resolved", "false_positive"):
            open_bugs += 1
        if f.type == "security":
            sec_count += 1
        if f.type == "code_review":
            rev_count += 1

    recent_jobs: list[dict[str, Any]] = []
    for j in jobs[:12]:
        duration_sec = None
        if j.started_at and j.completed_at:
            duration_sec = round((j.completed_at - j.started_at).total_seconds(), 2)
        recent_jobs.append(
            {
                "id": j.id,
                "repo_id": j.repo_id,
                "repository": repo_map.get(j.repo_id, j.repo_id),
                "status": j.status,
                "provider_used": j.provider_used,
                "total_findings": (j.summary_json or {}).get("total_findings", 0),
                "duration_seconds": duration_sec,
                "created_at": j.created_at.isoformat(),
            }
        )

    return AnalyticsSummaryResponse(
        total_repositories=len(repos),
        indexed_repositories=sum(1 for r in repos if r.indexing_status == "indexed"),
        total_indexed_files=sum(r.file_count for r in repos),
        total_jobs=len(jobs),
        completed_jobs=sum(
            1 for j in jobs if j.status in ("completed", "completed_with_warnings")
        ),
        total_findings=len(findings),
        open_bug_findings=open_bugs,
        security_findings=sec_count,
        code_review_findings=rev_count,
        test_suggestions_count=tests_count,
        severity_breakdown=sev_breakdown,
        category_breakdown=cat_breakdown,
        recent_jobs=recent_jobs,
    )


@router.get("/repositories/{repo_id}/compare", response_model=ScanComparisonResponse)
def compare_repository_scans(
    base_job_id: str | None = Query(default=None, description="Baseline analysis job ID"),
    target_job_id: str | None = Query(default=None, description="Target analysis job ID"),
    repo: Repository = Depends(get_owned_repository),
    db: Session = Depends(get_db),
) -> ScanComparisonResponse:
    """Compare findings between two analysis jobs of the same repository."""
    repo_jobs = list(
        db.scalars(
            select(AnalysisJob)
            .where(AnalysisJob.repo_id == repo.id)
            .order_by(AnalysisJob.created_at.desc())
        ).all()
    )
    if len(repo_jobs) < 2:
        return ScanComparisonResponse(
            repository_id=repo.id,
            comparable=False,
            message="Run another scan to compare",
        )

    resolved_target_id = target_job_id or repo_jobs[0].id
    resolved_base_id = base_job_id or repo_jobs[1].id
    if resolved_base_id == resolved_target_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "SAME_JOB_COMPARISON",
                "message": "Select two different analysis jobs to compare.",
            },
        )
    base_job = db.get(AnalysisJob, resolved_base_id)
    target_job = db.get(AnalysisJob, resolved_target_id)
    if (
        base_job is None
        or target_job is None
        or base_job.repo_id != repo.id
        or target_job.repo_id != repo.id
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "JOB_NOT_FOUND",
                "message": "Both analysis jobs must belong to this repository.",
            },
        )
    return ScanComparisonResponse(**compare_analysis_jobs(base_job, target_job, db))


@router.get("/repositories/{repo_id}/health-score", response_model=RepositoryHealthResponse)
def get_repository_health_score(
    repo: Repository = Depends(get_owned_repository),
    db: Session = Depends(get_db),
) -> RepositoryHealthResponse:
    """Compute repository health score and scan-by-scan trend from stored data."""
    return RepositoryHealthResponse(**compute_repository_health_score(repo, db))


@router.get("/repositories/{repo_id}/evolution", response_model=EvolutionTimelineResponse)
async def get_repository_evolution_timeline(
    repo: Repository = Depends(get_owned_repository),
    db: Session = Depends(get_db),
) -> EvolutionTimelineResponse:
    """Return GitHub commit timeline, most-changed files, and files with recurring findings."""
    return EvolutionTimelineResponse(**(await compute_evolution_timeline(repo, db)))


@router.post("/analysis/{job_id}/dependency-scan", response_model=DependencyScanResponse)
async def run_dependency_scan_for_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DependencyScanResponse:
    """Run pip-audit and npm audit in the Docker sandbox and store results as security findings."""
    job = _get_owned_job(job_id, user, db)
    repo_files = list(
        db.scalars(select(RepoFile).where(RepoFile.repo_id == job.repo_id)).all()
    )
    file_dicts: list[dict[str, Any]] = [
        {"file_path": rf.file_path, "content_text": rf.content_text} for rf in repo_files
    ]

    # If package.json is indexed but package-lock.json was skipped by file_filter, try fetching it read-only
    repo = db.get(Repository, job.repo_id)
    has_pkg_json = [f["file_path"] for f in file_dicts if f["file_path"].endswith("package.json")]
    has_lock = {f["file_path"] for f in file_dicts if f["file_path"].endswith("package-lock.json")}
    if repo and has_pkg_json and repo.repo_url.startswith("https://github.com/"):
        from app.ingestion.github_client import GitHubClient

        gh = GitHubClient()
        for pkg_path in has_pkg_json:
            lock_path = pkg_path[: -len("package.json")] + "package-lock.json"
            if lock_path not in has_lock:
                try:
                    content = await gh.fetch_file_content(
                        repo.owner, repo.name, lock_path, ref=repo.branch
                    )
                    if content:
                        file_dicts.append({"file_path": lock_path, "content_text": content})
                        has_lock.add(lock_path)
                except (OSError, ValueError, RuntimeError):
                    # Missing or inaccessible package-lock.json is reported by dependency scan notices
                    continue

    scan_result = await asyncio.to_thread(run_dependency_vulnerability_scan, file_dicts)

    existing_keys = {
        (f.file_path, f.scanner_source, f.rule_id, f.title)
        for f in db.scalars(
            select(Finding).where(Finding.job_id == job.id, Finding.type == "security")
        ).all()
    }

    findings_added = 0
    for item in scan_result["findings"]:
        key = (item["file_path"], item["scanner_source"], item["rule_id"], item["title"])
        if key not in existing_keys:
            db.add(
                Finding(
                    job_id=job.id,
                    repo_id=job.repo_id,
                    agent_name="security_guardian",
                    type="security",
                    category="vulnerable_dependency",
                    severity=item["severity"],
                    title=item["title"],
                    description=item["description"],
                    file_path=item["file_path"],
                    line_start=1,
                    line_end=1,
                    evidence=item["evidence"],
                    recommendation=item["recommendation"],
                    scanner_source=item["scanner_source"],
                    rule_id=item["rule_id"],
                    confidence=0.95,
                    status="needs_review",
                )
            )
            existing_keys.add(key)
            findings_added += 1

    if findings_added > 0:
        db.commit()

    vulns = [
        DependencyVulnerabilityItem(
            package=v["package"],
            version=v["version"],
            advisory_id=v["advisory_id"],
            fixed_version=v["fixed_version"],
            severity=v["severity"],
            file_path=v["file_path"],
            scanner_source=v["scanner_source"],
        )
        for v in scan_result["findings"]
    ]
    return DependencyScanResponse(
        job_id=job.id,
        pip_audit_status=scan_result["pip_audit_status"],
        npm_audit_status=scan_result["npm_audit_status"],
        container_isolated=scan_result["container_isolated"],
        findings_added=findings_added,
        notices=scan_result["notices"],
        vulnerabilities=vulns,
    )


@router.post("/repositories/review-pr", response_model=PullRequestReviewResponse)
async def review_pull_request(
    payload: PullRequestReviewRequest,
    user: User = Depends(get_current_user),
) -> PullRequestReviewResponse:
    """Fetch only a GitHub PR's changed files & diff (read-only) and analyze them with agents."""
    from app.ingestion.github import GitHubIntegrationError

    _ = user
    try:
        result = await review_github_pull_request(
            payload.pr_url,
            preferred_provider=payload.preferred_provider,
            preferred_model=payload.preferred_model,
        )
    except GitHubIntegrationError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    return PullRequestReviewResponse(**result)


@router.post("/repositories/{repo_id}/repomind/docs", response_model=RepoMindDocsResponse)
async def generate_repomind_docs(
    repo: Repository = Depends(get_owned_repository),
    db: Session = Depends(get_db),
) -> RepoMindDocsResponse:
    """Generate grounded Markdown documentation citing indexed files and line bounds."""
    return RepoMindDocsResponse(**(await generate_grounded_documentation(repo, db)))


@router.post(
    "/repositories/{repo_id}/repomind/explain-function",
    response_model=ExplainFunctionResponse,
)
async def explain_function_with_repomind(
    payload: ExplainFunctionRequest,
    repo: Repository = Depends(get_owned_repository),
    db: Session = Depends(get_db),
) -> ExplainFunctionResponse:
    """Explain an indexed function with exact file path and line numbers."""
    return ExplainFunctionResponse(
        **(
            await explain_repository_function(
                repo, payload.file_path, payload.function_name, db
            )
        )
    )


@router.get("/repositories/{repo_id}/coverage-gaps", response_model=CoverageGapResponse)
def get_repository_coverage_gaps(
    job_id: str | None = Query(default=None),
    repo: Repository = Depends(get_owned_repository),
    db: Session = Depends(get_db),
) -> CoverageGapResponse:
    """Detect indexed functions that do not yet have generated unit tests."""
    return CoverageGapResponse(**detect_coverage_gaps(repo, db, job_id=job_id))


@router.post(
    "/analysis/{job_id}/findings/{finding_id}/regression-test",
    response_model=TestSuggestionOut,
)
def create_regression_test_for_finding(
    job_id: str,
    finding_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TestSuggestionOut:
    """Generate and persist a syntax-validated regression test for a bug finding."""
    job = _get_owned_job(job_id, user, db)
    finding = db.get(Finding, finding_id)
    if finding is None or finding.job_id != job.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FINDING_NOT_FOUND", "message": "Finding not found for this job."},
        )
    rf = db.scalar(
        select(RepoFile).where(
            RepoFile.repo_id == job.repo_id, RepoFile.file_path == finding.file_path
        )
    )
    built = generate_regression_test_for_bug(finding, rf)
    ts = TestSuggestion(
        repo_id=job.repo_id,
        job_id=job.id,
        finding_id=finding.id,
        file_path=built["file_path"],
        function_name=built["function_name"],
        framework=built["framework"],
        language=built["language"],
        test_code=built["test_code"],
        test_plan_json={"type": "regression_test", "finding_id": finding.id},
        edge_cases_json=[f"Regression check for {finding.title}"],
        validation_status=built["validation_status"],
        validation_error=built["validation_error"],
    )
    db.add(ts)
    db.commit()
    db.refresh(ts)
    return TestSuggestionOut(
        id=ts.id,
        repo_id=ts.repo_id,
        job_id=ts.job_id,
        finding_id=ts.finding_id,
        file_path=ts.file_path,
        function_name=ts.function_name,
        framework=ts.framework,
        language=ts.language,
        test_code=ts.test_code,
        test_plan=ts.test_plan_json,
        edge_cases=ts.edge_cases_json,
        validation_status=ts.validation_status,
        validation_error=ts.validation_error,
        created_at=ts.created_at,
    )


@router.post("/tests/{test_id}/run-sandbox", response_model=TestSandboxRunResponse)
async def execute_test_suggestion_in_sandbox(
    test_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TestSandboxRunResponse:
    """Run a generated TestSuggestion inside an isolated --network=none Docker container."""
    ts = db.get(TestSuggestion, test_id)
    if ts is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TEST_NOT_FOUND", "message": "Test suggestion not found."},
        )
    repo = db.get(Repository, ts.repo_id)
    if repo is None or repo.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN", "message": "You do not own this test suggestion."},
        )
    repo_files = list(db.scalars(select(RepoFile).where(RepoFile.repo_id == repo.id)).all())
    result = await asyncio.to_thread(run_generated_test_in_sandbox, ts, repo_files)
    return TestSandboxRunResponse(**result)


@router.post("/security/attack-simulator", response_model=AttackSimulationResponse)
async def execute_security_attack_simulator(
    payload: AttackSimulatorRequest | None = None,
    user: User = Depends(get_current_user),
) -> AttackSimulationResponse:
    """Run SQLi, XSS, and Weak Auth simulations strictly against bundled sample apps in Docker."""
    _ = user
    targets = payload.targets if payload else None
    try:
        result = await asyncio.to_thread(run_security_attack_simulator, targets)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_SIMULATION_TARGET", "message": str(exc)},
        ) from exc
    return AttackSimulationResponse(**result)
