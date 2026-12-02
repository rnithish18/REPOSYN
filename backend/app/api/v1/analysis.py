"""Analysis job orchestration, agent run inspection, and finding management endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.orchestrator import AGENT_NAMES, run_analysis_job_sync
from app.api.deps import get_current_user, get_owned_repository
from app.database.session import get_db
from app.models import AgentRun, AnalysisJob, Finding, Repository, TestSuggestion, User
from app.schemas.analysis import (
    AgentRunOut,
    AnalysisJobListResponse,
    AnalysisJobResponse,
    FindingListResponse,
    FindingOut,
    StartAnalysisRequest,
    StartAnalysisResponse,
    TestSuggestionListResponse,
    TestSuggestionOut,
    UpdateFindingStatusRequest,
)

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
    payload: StartAnalysisRequest = StartAnalysisRequest(),
    repo: Repository = Depends(get_owned_repository),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StartAnalysisResponse:
    """Queue a LangGraph five-agent analysis job for an indexed repository."""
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
    finding_type: Optional[str] = Query(default=None, alias="type"),
    severity: Optional[str] = Query(default=None),
    file_path: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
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
        items=[
            FindingOut(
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
            for row in rows
        ],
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
    return FindingOut(
        id=finding.id,
        job_id=finding.job_id,
        repo_id=finding.repo_id,
        agent_name=finding.agent_name,
        type=finding.type,
        category=finding.category,
        severity=finding.severity,
        title=finding.title,
        description=finding.description,
        file_path=finding.file_path,
        line_start=finding.line_start,
        line_end=finding.line_end,
        evidence=finding.evidence,
        reproduction_scenario=finding.reproduction_scenario,
        recommendation=finding.recommendation,
        scanner_source=finding.scanner_source,
        rule_id=finding.rule_id,
        confidence=finding.confidence,
        status=finding.status,
        created_at=finding.created_at,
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
        items=[
            TestSuggestionOut(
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
            for r in rows
        ],
    )
