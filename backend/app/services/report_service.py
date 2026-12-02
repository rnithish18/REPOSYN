"""Repository intelligence report generation (JSON and Markdown)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.redaction import redact_secrets
from app.models import AgentRun, AnalysisJob, Finding, Repository, TestSuggestion


def build_repository_report(
    repo: Repository,
    db: Session,
    *,
    job: Optional[AnalysisJob] = None,
) -> Dict[str, Any]:
    """Assemble a complete evidence-backed JSON report for a repository and latest job."""
    if job is None:
        job = db.scalar(
            select(AnalysisJob)
            .where(AnalysisJob.repo_id == repo.id)
            .order_by(AnalysisJob.created_at.desc())
        )

    arch = repo.architecture_json or {}
    findings: List[Finding] = []
    agent_runs: List[AgentRun] = []
    tests: List[TestSuggestion] = []

    if job is not None:
        findings = list(
            db.scalars(
                select(Finding).where(Finding.job_id == job.id).order_by(Finding.created_at.asc())
            ).all()
        )
        agent_runs = list(
            db.scalars(
                select(AgentRun).where(AgentRun.job_id == job.id).order_by(AgentRun.created_at.asc())
            ).all()
        )
        tests = list(
            db.scalars(
                select(TestSuggestion)
                .where(TestSuggestion.job_id == job.id)
                .order_by(TestSuggestion.created_at.asc())
            ).all()
        )

    severity_dist: Dict[str, int] = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
    category_dist: Dict[str, int] = {}
    type_dist: Dict[str, int] = {}

    serialized_findings: List[Dict[str, Any]] = []
    for f in findings:
        severity_dist[f.severity] = severity_dist.get(f.severity, 0) + 1
        category_dist[f.category] = category_dist.get(f.category, 0) + 1
        type_dist[f.type] = type_dist.get(f.type, 0) + 1
        serialized_findings.append(
            {
                "id": f.id,
                "agent": f.agent_name,
                "type": f.type,
                "category": f.category,
                "severity": f.severity,
                "title": redact_secrets(f.title),
                "description": redact_secrets(f.description),
                "file_path": f.file_path,
                "line_start": f.line_start,
                "line_end": f.line_end,
                "evidence": redact_secrets(f.evidence),
                "reproduction_scenario": f.reproduction_scenario,
                "recommendation": redact_secrets(f.recommendation),
                "scanner_source": f.scanner_source,
                "rule_id": f.rule_id,
                "confidence": f.confidence,
                "status": f.status,
            }
        )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "repository": {
            "id": repo.id,
            "owner": repo.owner,
            "name": repo.name,
            "repo_url": repo.repo_url,
            "branch": repo.branch,
            "commit_sha": repo.commit_sha,
            "file_count": repo.file_count,
            "skipped_file_count": repo.skipped_file_count,
            "total_bytes": repo.total_bytes,
            "indexing_status": repo.indexing_status,
        },
        "architecture": arch.get("agent_architecture") or {},
        "code_summary": arch.get("code_summary") or {},
        "dependency_summary": arch.get("dependency_summary") or {},
        "latest_job": (
            {
                "id": job.id,
                "status": job.status,
                "provider_used": job.provider_used,
                "model_used": job.model_used,
                "started_at": job.started_at.isoformat() if job.started_at else None,
                "completed_at": job.completed_at.isoformat() if job.completed_at else None,
                "summary": job.summary_json or {},
                "agent_runs": [
                    {
                        "agent_name": r.agent_name,
                        "status": r.status,
                        "provider_mode": r.provider_mode,
                        "duration_ms": r.duration_ms,
                    }
                    for r in agent_runs
                ],
            }
            if job
            else None
        ),
        "severity_distribution": severity_dist,
        "category_distribution": category_dist,
        "type_distribution": type_dist,
        "findings": serialized_findings,
        "test_suggestions": [
            {
                "id": t.id,
                "file_path": t.file_path,
                "function_name": t.function_name,
                "framework": t.framework,
                "language": t.language,
                "validation_status": t.validation_status,
                "edge_cases": t.edge_cases_json or [],
            }
            for t in tests
        ],
        "limitations": [
            "Static analysis and AI review surface potential risks requiring human verification; they do not prove the absence of defects.",
            "Generated tests are syntax-validated only and are never executed automatically on the API server.",
        ],
    }


def render_report_markdown(report: Dict[str, Any]) -> str:
    """Render a structured Markdown export of the repository analysis report."""
    repo = report["repository"]
    lines = [
        f"# REPOSYN Repository Intelligence Report — {repo['owner']}/{repo['name']}",
        "",
        f"- **Branch:** `{repo['branch']}`",
        f"- **Commit SHA:** `{repo.get('commit_sha') or 'unknown'}`",
        f"- **Generated At:** {report['generated_at']}",
        f"- **Indexed Files:** {repo['file_count']} (skipped {repo['skipped_file_count']})",
        "",
        "## Severity Distribution",
        "",
    ]
    for sev, count in report["severity_distribution"].items():
        lines.append(f"- **{sev.upper()}:** {count}")

    arch = report.get("architecture") or {}
    if arch.get("overview"):
        lines.extend(["", "## Architecture Overview", "", arch["overview"]])
    if arch.get("architecture_summary"):
        lines.extend(["", arch["architecture_summary"]])

    lines.extend(["", f"## Findings ({len(report['findings'])})", ""])
    if not report["findings"]:
        lines.append("No findings recorded for the latest analysis job.")
    else:
        for idx, f in enumerate(report["findings"], start=1):
            loc = f"{f['file_path']}:{f['line_start']}" if f.get("line_start") else f["file_path"]
            lines.append(
                f"### {idx}. [{f['severity'].upper()}] {f['title']} (`{loc}`)"
            )
            lines.append(f"- **Category:** {f['category']} | **Source:** {f['scanner_source']} | **Status:** {f['status']}")
            lines.append(f"- **Description:** {f['description']}")
            if f.get("evidence"):
                lines.append(f"- **Evidence:** `{f['evidence']}`")
            if f.get("recommendation"):
                lines.append(f"- **Recommendation:** {f['recommendation']}")
            lines.append("")

    lines.extend(
        [
            "## Limitations",
            "",
            *[f"- {lim}" for lim in report["limitations"]],
        ]
    )
    return "\n".join(lines)
