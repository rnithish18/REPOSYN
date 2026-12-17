"""LangGraph multi-agent orchestration workflow with parallel fan-out, timeouts, and partial-failure resilience."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, Coroutine
from typing import Any

from langgraph.graph import END, START, StateGraph
from sqlalchemy import delete, select

from app.agents.bug_agent import run_bug_hunter_agent
from app.agents.repository_agent import run_repository_intelligence_agent
from app.agents.review_agent import run_code_review_agent
from app.agents.security_agent import run_security_guardian_agent
from app.agents.state import AgentExecutionSummary, OrchestratorState
from app.agents.test_agent import run_test_architect_agent
from app.analysis.findings import validate_and_deduplicate_findings
from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.redaction import redact_secrets
from app.database.base import utc_now
from app.database.session import get_session_factory
from app.models import (
    AgentRun,
    AnalysisJob,
    DependencyEdge,
    Finding,
    RepoFile,
    Repository,
    TestSuggestion,
    User,
)

logger = get_logger("orchestrator")

AGENT_NAMES = (
    "repository_intelligence",
    "bug_hunter",
    "security_guardian",
    "test_architect",
    "code_review",
)


def _update_job_progress(job_id: str, *, stage: str, progress: int, status: str | None = None) -> bool:
    """Update AnalysisJob progress in DB and return True if cancellation was requested."""
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        job = db.get(AnalysisJob, job_id)
        if job is None:
            return True
        if job.cancel_requested:
            return True
        job.current_stage = stage
        job.progress_pct = progress
        if status:
            job.status = status
        db.commit()
        return bool(job.cancel_requested)


def _mark_agent_running(job_id: str, agent_name: str, activity: str) -> None:
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        run = db.scalar(
            select(AgentRun).where(
                AgentRun.job_id == job_id, AgentRun.agent_name == agent_name
            )
        )
        if run is not None:
            run.status = "running"
            run.current_activity = (activity or "running")[:250]
            run.progress_pct = 25
            run.started_at = utc_now()
            db.commit()


def _finalize_agent_run(
    job_id: str,
    summary: dict[str, Any],
    result_payload: dict[str, Any] | None = None,
) -> None:
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        run = db.scalar(
            select(AgentRun).where(
                AgentRun.job_id == job_id,
                AgentRun.agent_name == summary["agent_name"],
            )
        )
        if run is not None:
            run.status = str(summary["status"])[:40]
            run.current_activity = str(summary.get("summary_text") or summary["status"])[:250]
            run.progress_pct = 100
            run.provider_mode = str(summary.get("provider_mode", "deterministic_only"))[:40]
            run.model_used = (str(summary["model_used"])[:120] if summary.get("model_used") else None)
            run.duration_ms = int(summary.get("duration_ms") or 0)
            run.error_message = summary.get("error_message")
            run.result_json = result_payload or summary.get("metrics") or {}
            run.completed_at = utc_now()
            db.commit()


async def _run_agent_guarded(
    state: OrchestratorState,
    *,
    agent_name: str,
    activity: str,
    coro_factory: Callable[[OrchestratorState], Coroutine[Any, Any, dict[str, Any]]],
) -> dict[str, Any]:
    """Execute one agent under timeout and error isolation so sibling agents survive failures."""
    job_id = state["job_id"]
    if state.get("cancelled"):
        summary = AgentExecutionSummary(
            agent_name=agent_name,
            status="cancelled",
            summary_text="Cancelled before execution.",
        ).model_dump()
        _finalize_agent_run(job_id, summary)
        return {"agent_summaries": [summary]}

    _mark_agent_running(job_id, agent_name, activity)
    settings = get_settings()
    t0 = time.perf_counter()

    try:
        output = await asyncio.wait_for(
            coro_factory(state),
            timeout=float(settings.agent_timeout_seconds),
        )
        summaries = output.get("agent_summaries") or []
        if summaries:
            result_payload = output.get("architecture_report") or summaries[0].get("metrics")
            _finalize_agent_run(job_id, summaries[0], result_payload=result_payload)
        return output
    except TimeoutError:
        duration_ms = int((time.perf_counter() - t0) * 1000)
        msg = f"Agent `{agent_name}` timed out after {settings.agent_timeout_seconds}s."
        logger.warning("%s (job=%s)", msg, job_id)
        summary = AgentExecutionSummary(
            agent_name=agent_name,
            status="failed",
            duration_ms=duration_ms,
            summary_text=msg,
            error_message=msg,
        ).model_dump()
        _finalize_agent_run(job_id, summary)
        return {"agent_summaries": [summary], "warnings": [msg]}
    except Exception as exc:  # noqa: BLE001 - isolate individual agent failures so other agents complete
        duration_ms = int((time.perf_counter() - t0) * 1000)
        msg = f"Agent `{agent_name}` failed ({type(exc).__name__}): {redact_secrets(str(exc))[:200]}"
        logger.warning("%s (job=%s)", msg, job_id)
        summary = AgentExecutionSummary(
            agent_name=agent_name,
            status="failed",
            duration_ms=duration_ms,
            summary_text=f"Failed ({type(exc).__name__})",
            error_message=msg,
        ).model_dump()
        _finalize_agent_run(job_id, summary)
        return {"agent_summaries": [summary], "warnings": [msg]}


async def _node_load_context(state: OrchestratorState) -> dict[str, Any]:
    job_id = state["job_id"]
    cancelled = _update_job_progress(
        job_id, stage="loading_repository_context", progress=10, status="running"
    )
    if cancelled:
        return {"cancelled": True}

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        repo = db.get(Repository, state["repo_id"])
        user = db.get(User, state["user_id"])
        if repo is None:
            return {"cancelled": True, "warnings": ["Repository no longer exists."]}

        file_rows = db.scalars(
            select(RepoFile).where(RepoFile.repo_id == repo.id).order_by(RepoFile.file_path.asc())
        ).all()
        edge_rows = db.scalars(
            select(DependencyEdge).where(DependencyEdge.repo_id == repo.id)
        ).all()

        files = [
            {
                "id": f.id,
                "file_path": f.file_path,
                "language": f.language,
                "line_count": f.line_count,
                "content_text": f.content_text,
                "symbols_json": f.symbols_json,
            }
            for f in file_rows
        ]
        edges = [
            {
                "source_file": e.source_file,
                "target_file": e.target_file,
                "relation": e.relation,
                "is_cycle": e.is_cycle,
            }
            for e in edge_rows
        ]
        arch = repo.architecture_json or {}
        repo_meta = {
            "id": repo.id,
            "owner": repo.owner,
            "name": repo.name,
            "branch": repo.branch,
            "commit_sha": repo.commit_sha,
            "file_count": repo.file_count,
            "code_summary": arch.get("code_summary") or {},
            "dependency_summary": arch.get("dependency_summary") or {},
        }
        pref_provider = user.preferred_provider if user else "auto"
        pref_model = user.preferred_model if user else None

    return {
        "preferred_provider": pref_provider,
        "preferred_model": pref_model,
        "repo_metadata": repo_meta,
        "files": files,
        "dependency_edges": edges,
        "cancelled": False,
    }


async def _node_static_scans(state: OrchestratorState) -> dict[str, Any]:
    """Run deterministic static-analysis scanners (expanded in Phase 6)."""
    if state.get("cancelled") or _update_job_progress(
        state["job_id"], stage="running_static_analysis", progress=25
    ):
        return {"cancelled": True, "static_signals": [], "scanner_metadata": {}}

    # Phase 6 plugs Ruff, Bandit, Semgrep, and detect-secrets directly here via app.analysis.static_analysis
    try:
        from app.analysis.static_analysis import run_static_scanners

        signals, meta = await run_static_scanners(state.get("files", []))
        return {"static_signals": signals, "scanner_metadata": meta}
    except ImportError:
        return {"static_signals": [], "scanner_metadata": {"status": "not_installed"}}


async def _node_repository_agent(state: OrchestratorState) -> dict[str, Any]:
    if state.get("cancelled") or _update_job_progress(
        state["job_id"], stage="repository_intelligence", progress=40
    ):
        return {"cancelled": True}
    return await _run_agent_guarded(
        state,
        agent_name="repository_intelligence",
        activity="Mapping architecture, entry points, and module dependencies",
        coro_factory=run_repository_intelligence_agent,
    )


async def _node_bug_hunter(state: OrchestratorState) -> dict[str, Any]:
    return await _run_agent_guarded(
        state,
        agent_name="bug_hunter",
        activity="Inspecting logic, boundary conditions, and exception handling",
        coro_factory=run_bug_hunter_agent,
    )


async def _node_security_guardian(state: OrchestratorState) -> dict[str, Any]:
    return await _run_agent_guarded(
        state,
        agent_name="security_guardian",
        activity="Reviewing unsafe code patterns, secrets, and scanner outputs",
        coro_factory=run_security_guardian_agent,
    )


async def _node_test_architect(state: OrchestratorState) -> dict[str, Any]:
    return await _run_agent_guarded(
        state,
        agent_name="test_architect",
        activity="Designing edge cases and syntax-validated unit test suites",
        coro_factory=run_test_architect_agent,
    )


async def _node_code_review(state: OrchestratorState) -> dict[str, Any]:
    return await _run_agent_guarded(
        state,
        agent_name="code_review",
        activity="Evaluating complexity, duplication, readability, and docs",
        coro_factory=run_code_review_agent,
    )


async def _node_validate_and_persist(state: OrchestratorState) -> dict[str, Any]:
    job_id = state["job_id"]
    _update_job_progress(job_id, stage="validating_and_persisting_results", progress=90)

    known_paths = {f["file_path"] for f in state.get("files", [])}
    deduped_findings = validate_and_deduplicate_findings(
        state.get("findings", []), known_paths=known_paths if known_paths else None
    )
    test_suggestions = state.get("test_suggestions", [])
    summaries = state.get("agent_summaries", [])
    warnings = list(state.get("warnings", []))

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        job = db.get(AnalysisJob, job_id)
        if job is None:
            return {}

        repo = db.get(Repository, job.repo_id)
        agent_run_map = {
            r.agent_name: r.id
            for r in db.scalars(select(AgentRun).where(AgentRun.job_id == job_id)).all()
        }

        db.execute(delete(Finding).where(Finding.job_id == job_id))
        db.execute(delete(TestSuggestion).where(TestSuggestion.job_id == job_id))
        db.flush()

        severity_counts: dict[str, int] = {}
        type_counts: dict[str, int] = {}

        for item in deduped_findings:
            sev = item["severity"]
            ftype = item["type"]
            severity_counts[sev] = severity_counts.get(sev, 0) + 1
            type_counts[ftype] = type_counts.get(ftype, 0) + 1
            db.add(
                Finding(
                    job_id=job_id,
                    repo_id=job.repo_id,
                    agent_run_id=agent_run_map.get(item["agent"]),
                    agent_name=item["agent"],
                    type=ftype,
                    category=item["category"],
                    severity=sev,
                    title=item["title"],
                    description=item["description"],
                    file_path=item["file_path"],
                    line_start=item.get("line_start"),
                    line_end=item.get("line_end"),
                    evidence=item.get("evidence", ""),
                    reproduction_scenario=item.get("reproduction_scenario"),
                    recommendation=item.get("recommendation", ""),
                    scanner_source=item.get("scanner_source", "agent"),
                    rule_id=item.get("rule_id"),
                    confidence=float(item.get("confidence", 0.5)),
                    status=item.get("verification_status", "needs_review"),
                )
            )

        for test_item in test_suggestions:
            db.add(
                TestSuggestion(
                    repo_id=job.repo_id,
                    job_id=job_id,
                    file_path=test_item["file_path"],
                    function_name=test_item["function_name"],
                    framework=test_item.get("framework", "pytest"),
                    language=test_item.get("language", "python"),
                    test_code=test_item["test_code"],
                    test_plan_json=test_item.get("test_plan") or {},
                    edge_cases_json=test_item.get("edge_cases") or [],
                    validation_status=test_item.get("validation_status", "not_checked"),
                    validation_error=test_item.get("validation_error"),
                )
            )

        if repo is not None and state.get("architecture_report"):
            arch = dict(repo.architecture_json or {})
            arch["agent_architecture"] = state["architecture_report"]
            repo.architecture_json = arch
            db.add(repo)

        failed_agents = [s["agent_name"] for s in summaries if s.get("status") == "failed"]
        warn_agents = [
            s["agent_name"] for s in summaries if s.get("status") == "completed_with_warnings"
        ]
        live_providers = [
            (s.get("provider_mode"), s.get("model_used"))
            for s in summaries
            if s.get("provider_mode") not in (None, "deterministic_only")
        ]

        if job.cancel_requested or state.get("cancelled"):
            final_status = "cancelled"
        elif failed_agents and len(failed_agents) == len(AGENT_NAMES):
            final_status = "failed"
        elif failed_agents or warn_agents or warnings:
            final_status = "completed_with_warnings"
        else:
            final_status = "completed"

        job.status = final_status
        job.progress_pct = 100
        job.current_stage = final_status
        job.provider_used = live_providers[0][0] if live_providers else "deterministic_only"
        job.model_used = live_providers[0][1] if live_providers else None
        job.completed_at = utc_now()
        job.summary_json = {
            "total_findings": len(deduped_findings),
            "severity_counts": severity_counts,
            "type_counts": type_counts,
            "test_suggestions_count": len(test_suggestions),
            "failed_agents": failed_agents,
            "warnings": warnings,
            "scanner_metadata": state.get("scanner_metadata") or {},
        }
        if failed_agents:
            job.error_message = f"Partial failure in agent(s): {', '.join(failed_agents)}"

        db.commit()

    return {}


def build_analysis_graph():
    """Build and compile the LangGraph StateGraph for multi-agent repository analysis."""
    graph = StateGraph(OrchestratorState)
    graph.add_node("load_context", _node_load_context)
    graph.add_node("static_scans", _node_static_scans)
    graph.add_node("repository_intelligence", _node_repository_agent)
    graph.add_node("bug_hunter", _node_bug_hunter)
    graph.add_node("security_guardian", _node_security_guardian)
    graph.add_node("test_architect", _node_test_architect)
    graph.add_node("code_review", _node_code_review)
    graph.add_node("validate_and_persist", _node_validate_and_persist)

    graph.add_edge(START, "load_context")
    graph.add_edge("load_context", "static_scans")
    graph.add_edge("static_scans", "repository_intelligence")

    # Parallel fan-out across 4 specialist agents once repository intelligence completes
    graph.add_edge("repository_intelligence", "bug_hunter")
    graph.add_edge("repository_intelligence", "security_guardian")
    graph.add_edge("repository_intelligence", "test_architect")
    graph.add_edge("repository_intelligence", "code_review")

    graph.add_edge(
        ["bug_hunter", "security_guardian", "test_architect", "code_review"],
        "validate_and_persist",
    )
    graph.add_edge("validate_and_persist", END)
    return graph.compile()


_compiled_graph = build_analysis_graph()


async def execute_analysis_job_async(job_id: str, repo_id: str, user_id: str, options: dict[str, bool]) -> None:
    """Invoke compiled LangGraph orchestrator with overall timeout protection."""
    settings = get_settings()
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        job = db.get(AnalysisJob, job_id)
        if job is None:
            return
        job.started_at = utc_now()
        job.status = "running"
        db.commit()

    initial_state: OrchestratorState = {
        "job_id": job_id,
        "repo_id": repo_id,
        "user_id": user_id,
        "options": options,
        "findings": [],
        "test_suggestions": [],
        "agent_summaries": [],
        "warnings": [],
    }
    try:
        await asyncio.wait_for(
            _compiled_graph.ainvoke(initial_state),
            timeout=float(settings.analysis_timeout_seconds),
        )
    except Exception as exc:  # noqa: BLE001 - persist failed job state on unexpected orchestrator error
        logger.error("Analysis job=%s failed unexpectedly: %s", job_id, type(exc).__name__)
        with SessionLocal() as db:
            job = db.get(AnalysisJob, job_id)
            if job is not None and job.status not in ("completed", "completed_with_warnings", "cancelled"):
                job.status = "failed"
                job.current_stage = "failed"
                job.error_message = "We couldn't complete this scan. Check the logs or try again."
                job.completed_at = utc_now()
                db.commit()


def run_analysis_job_sync(job_id: str, repo_id: str, user_id: str, options: dict[str, bool]) -> None:
    """Synchronous runner entrypoint for FastAPI BackgroundTasks."""
    asyncio.run(execute_analysis_job_async(job_id, repo_id, user_id, options))
