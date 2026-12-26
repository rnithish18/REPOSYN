"""Scan Comparison and Repository Health Score computation using stored database records."""

from __future__ import annotations

import math
from collections import Counter
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingestion.github import GitHubClient, GitHubIntegrationError
from app.models import AnalysisJob, Finding, RepoFile, Repository, TestSuggestion

HEALTH_SCORE_FORMULA = (
    "100 - min(50, (10*critical + 5*high + 2*medium + 0.5*low + 0.1*info) / max(1, sqrt(files))) "
    "- min(25, 25 * complex_function_ratio) "
    "- min(25, 25 * untested_function_ratio)  [Scale: 0-100, higher is healthier]"
)

_SEVERITY_WEIGHTS: dict[str, float] = {
    "critical": 10.0,
    "high": 5.0,
    "medium": 2.0,
    "low": 0.5,
    "info": 0.1,
}


def _finding_fingerprint(finding: Finding) -> tuple[str, str, str, int]:
    """Stable normalized key for matching findings across two scans of the same repo."""
    rule_or_title = (finding.rule_id or finding.title or "").strip().lower()
    return (
        (finding.type or "").strip().lower(),
        (finding.file_path or "").strip(),
        rule_or_title,
        int(finding.line_start or 0),
    )


def _serialize_compare_finding(finding: Finding) -> dict[str, Any]:
    return {
        "id": finding.id,
        "type": finding.type,
        "severity": finding.severity,
        "title": finding.title,
        "file_path": finding.file_path,
        "line_start": finding.line_start,
        "scanner_source": finding.scanner_source,
        "rule_id": finding.rule_id,
        "status": finding.status,
    }


def compare_analysis_jobs(
    base_job: AnalysisJob,
    target_job: AnalysisJob,
    db: Session,
) -> dict[str, Any]:
    """Compare findings between base_job and target_job (new, resolved, unchanged)."""
    base_findings = list(
        db.scalars(
            select(Finding)
            .where(Finding.job_id == base_job.id)
            .order_by(Finding.file_path.asc(), Finding.line_start.asc())
        ).all()
    )
    target_findings = list(
        db.scalars(
            select(Finding)
            .where(Finding.job_id == target_job.id)
            .order_by(Finding.file_path.asc(), Finding.line_start.asc())
        ).all()
    )

    base_counts = Counter(_finding_fingerprint(f) for f in base_findings)
    target_counts = Counter(_finding_fingerprint(f) for f in target_findings)

    # Match occurrences deterministically so identical fingerprints compare cleanly
    unchanged: list[dict[str, Any]] = []
    new_list: list[dict[str, Any]] = []
    matched_for_unchanged: Counter[tuple[str, str, str, int]] = Counter()

    for f in target_findings:
        fp = _finding_fingerprint(f)
        if matched_for_unchanged[fp] < base_counts[fp]:
            matched_for_unchanged[fp] += 1
            unchanged.append(_serialize_compare_finding(f))
        else:
            new_list.append(_serialize_compare_finding(f))

    resolved_list: list[dict[str, Any]] = []
    seen_base: Counter[tuple[str, str, str, int]] = Counter()
    for f in base_findings:
        fp = _finding_fingerprint(f)
        if seen_base[fp] < target_counts[fp]:
            seen_base[fp] += 1
        else:
            resolved_list.append(_serialize_compare_finding(f))

    return {
        "repository_id": base_job.repo_id,
        "comparable": True,
        "message": None,
        "base_job_id": base_job.id,
        "target_job_id": target_job.id,
        "base_created_at": base_job.created_at,
        "target_created_at": target_job.created_at,
        "base_total": len(base_findings),
        "target_total": len(target_findings),
        "new_count": len(new_list),
        "resolved_count": len(resolved_list),
        "unchanged_count": len(unchanged),
        "new_findings": new_list,
        "resolved_findings": resolved_list,
        "unchanged_findings": unchanged,
    }


def _extract_complexity_metrics(repo_files: list[RepoFile]) -> tuple[int, int]:
    """Return (total_functions, complex_functions) from stored RepoFile.symbols_json."""
    total_functions = 0
    complex_functions = 0
    for rf in repo_files:
        symbols = rf.symbols_json or {}
        functions = symbols.get("functions") if isinstance(symbols, dict) else None
        if not isinstance(functions, list):
            continue
        for fn in functions:
            if not isinstance(fn, dict):
                continue
            total_functions += 1
            start = int(fn.get("line_start") or fn.get("lineno") or 1)
            end = int(fn.get("line_end") or fn.get("end_lineno") or start)
            complexity = int(fn.get("complexity") or 0)
            if complexity > 10 or (end - start + 1) > 40:
                complex_functions += 1
    return total_functions, complex_functions


def compute_repository_health_score(repo: Repository, db: Session) -> dict[str, Any]:
    """Compute repository health score and real scan-by-scan trend from stored records."""
    jobs = list(
        db.scalars(
            select(AnalysisJob)
            .where(AnalysisJob.repo_id == repo.id)
            .order_by(AnalysisJob.created_at.asc())
        ).all()
    )

    if not jobs:
        return {
            "repository_id": repo.id,
            "scan_count": 0,
            "current_score": None,
            "formula": HEALTH_SCORE_FORMULA,
            "breakdown": None,
            "trend": [],
        }

    repo_files = list(db.scalars(select(RepoFile).where(RepoFile.repo_id == repo.id)).all())
    file_scale = max(1.0, math.sqrt(len(repo_files)))
    total_functions, complex_functions = _extract_complexity_metrics(repo_files)
    if total_functions > 0:
        complexity_penalty = round(min(25.0, (complex_functions / total_functions) * 25.0), 2)
    else:
        complexity_penalty = 0.0

    job_ids = [j.id for j in jobs]
    all_findings = list(db.scalars(select(Finding).where(Finding.job_id.in_(job_ids))).all())
    all_tests = list(db.scalars(select(TestSuggestion).where(TestSuggestion.job_id.in_(job_ids))).all())

    findings_by_job: dict[str, list[Finding]] = {jid: [] for jid in job_ids}
    for f in all_findings:
        findings_by_job.setdefault(f.job_id, []).append(f)

    tests_by_job: dict[str, int] = {jid: 0 for jid in job_ids}
    for t in all_tests:
        tests_by_job[t.job_id] = tests_by_job.get(t.job_id, 0) + 1

    trend: list[dict[str, Any]] = []
    latest_breakdown: dict[str, Any] | None = None

    for job in jobs:
        job_findings = findings_by_job.get(job.id, [])
        open_findings = [
            f for f in job_findings if f.status not in ("resolved", "false_positive")
        ]
        raw_sev = sum(
            _SEVERITY_WEIGHTS.get((f.severity or "info").lower(), 0.1)
            for f in open_findings
        )
        severity_penalty = round(min(50.0, raw_sev / file_scale), 2)

        test_count = tests_by_job.get(job.id, 0)
        if total_functions > 0:
            untested_ratio = max(0.0, (total_functions - test_count) / total_functions)
            coverage_gap_penalty = round(min(25.0, untested_ratio * 25.0), 2)
        else:
            coverage_gap_penalty = 0.0

        score = round(
            max(0.0, min(100.0, 100.0 - severity_penalty - complexity_penalty - coverage_gap_penalty)),
            1,
        )
        trend.append(
            {
                "job_id": job.id,
                "created_at": job.created_at,
                "status": job.status,
                "score": score,
                "open_findings": len(open_findings),
                "severity_penalty": severity_penalty,
                "complexity_penalty": complexity_penalty,
                "coverage_gap_penalty": coverage_gap_penalty,
            }
        )
        latest_breakdown = {
            "severity_penalty": severity_penalty,
            "complexity_penalty": complexity_penalty,
            "coverage_gap_penalty": coverage_gap_penalty,
            "open_findings": len(open_findings),
            "complex_functions": complex_functions,
            "total_functions": total_functions,
            "test_suggestions": test_count,
        }

    return {
        "repository_id": repo.id,
        "scan_count": len(trend),
        "current_score": trend[-1]["score"],
        "formula": HEALTH_SCORE_FORMULA,
        "breakdown": latest_breakdown,
        "trend": trend,
    }


async def compute_evolution_timeline(
    repo: Repository,
    db: Session,
    github_client: GitHubClient | None = None,
) -> dict[str, Any]:
    """Build commit timeline + most-changed files from GitHub and recurring-finding files from DB."""
    jobs = list(
        db.scalars(
            select(AnalysisJob)
            .where(AnalysisJob.repo_id == repo.id)
            .order_by(AnalysisJob.created_at.desc())
        ).all()
    )
    job_ids = [j.id for j in jobs]
    recurring_files: list[dict[str, Any]] = []
    if job_ids:
        findings = list(db.scalars(select(Finding).where(Finding.job_id.in_(job_ids))).all())
        by_file: dict[str, dict[str, Any]] = {}
        for f in findings:
            fp = f.file_path or "unknown"
            entry = by_file.setdefault(
                fp,
                {
                    "file_path": fp,
                    "total_findings": 0,
                    "scan_ids": set(),
                    "categories": Counter(),
                },
            )
            entry["total_findings"] += 1
            entry["scan_ids"].add(f.job_id)
            entry["categories"][f.category or f.type or "finding"] += 1

        ranked = sorted(
            by_file.values(),
            key=lambda x: (len(x["scan_ids"]), x["total_findings"]),
            reverse=True,
        )[:12]
        for r in ranked:
            recurring_files.append(
                {
                    "file_path": r["file_path"],
                    "scan_occurrences": len(r["scan_ids"]),
                    "total_findings": r["total_findings"],
                    "top_category": r["categories"].most_common(1)[0][0],
                }
            )

    commits: list[dict[str, Any]] = []
    most_changed_files: list[dict[str, Any]] = []
    github_notice: str | None = None

    if repo.repo_url.startswith("https://github.com/"):
        gh = github_client or GitHubClient()
        try:
            commits, most_changed_files = await gh.fetch_commit_timeline(
                repo.owner, repo.name, branch=repo.branch or repo.default_branch or "main"
            )
        except GitHubIntegrationError as exc:
            github_notice = exc.message
    else:
        github_notice = "Commit history is only fetched for connected GitHub repositories."

    return {
        "repository_id": repo.id,
        "branch": repo.branch or repo.default_branch or "main",
        "scan_count": len(jobs),
        "commits": commits,
        "most_changed_files": most_changed_files,
        "recurring_finding_files": recurring_files,
        "github_notice": github_notice,
    }
