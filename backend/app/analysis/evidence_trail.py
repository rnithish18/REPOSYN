"""Evidence Trail: deterministic verification of each finding's commit, file, and line bounds."""

from __future__ import annotations

from typing import Any

from app.core.redaction import redact_secrets
from app.models import Finding, RepoFile, Repository


def validate_finding_evidence(
    finding: Finding,
    repo: Repository,
    file_by_path: dict[str, RepoFile],
    *,
    context_lines: int = 2,
) -> dict[str, Any]:
    """Validate commit, indexed file existence, and 1-based line bounds for a single finding."""
    commit_sha = repo.commit_sha or repo.branch
    commit_valid = bool(commit_sha)
    repo_file = file_by_path.get(finding.file_path)

    if repo_file is None:
        return {
            "finding_id": finding.id,
            "file_path": finding.file_path,
            "commit_sha": commit_sha,
            "commit_valid": commit_valid,
            "file_exists": False,
            "line_start": finding.line_start,
            "line_end": finding.line_end,
            "total_lines": 0,
            "line_valid": False,
            "evidence_status": "missing_file",
            "source_excerpt": "",
            "verification_notes": f"File `{finding.file_path}` was not found in the indexed tree at `{commit_sha}`.",
        }

    lines = (repo_file.content_text or "").splitlines()
    total_lines = len(lines)
    ls = finding.line_start
    le = finding.line_end if finding.line_end is not None else ls

    if ls is None:
        return {
            "finding_id": finding.id,
            "file_path": finding.file_path,
            "commit_sha": commit_sha,
            "commit_valid": commit_valid,
            "file_exists": True,
            "line_start": None,
            "line_end": None,
            "total_lines": total_lines,
            "line_valid": False,
            "evidence_status": "no_line_info",
            "source_excerpt": "",
            "verification_notes": f"File exists ({total_lines} lines) at `{commit_sha}`, but finding has no line range.",
        }

    line_valid = total_lines > 0 and 1 <= ls <= le <= total_lines
    if not line_valid:
        return {
            "finding_id": finding.id,
            "file_path": finding.file_path,
            "commit_sha": commit_sha,
            "commit_valid": commit_valid,
            "file_exists": True,
            "line_start": ls,
            "line_end": le,
            "total_lines": total_lines,
            "line_valid": False,
            "evidence_status": "partial_line_mismatch",
            "source_excerpt": "",
            "verification_notes": (
                f"Cited lines {ls}-{le} fall outside `{finding.file_path}` bounds (1-{total_lines})."
            ),
        }

    lo = max(1, ls - context_lines)
    hi = min(total_lines, le + context_lines)
    numbered = [f"{idx}: {lines[idx - 1]}" for idx in range(lo, hi + 1)]
    excerpt = redact_secrets("\n".join(numbered))

    return {
        "finding_id": finding.id,
        "file_path": finding.file_path,
        "commit_sha": commit_sha,
        "commit_valid": commit_valid,
        "file_exists": True,
        "line_start": ls,
        "line_end": le,
        "total_lines": total_lines,
        "line_valid": True,
        "evidence_status": "verified",
        "source_excerpt": excerpt,
        "verification_notes": f"Verified at commit `{commit_sha}` ({finding.file_path}:{ls}-{le} of {total_lines}).",
    }


def build_evidence_trail_for_job(
    findings: list[Finding],
    repo: Repository,
    repo_files: list[RepoFile],
) -> dict[str, Any]:
    """Validate all findings in an analysis job and return summary + per-finding evidence records."""
    file_by_path = {rf.file_path: rf for rf in repo_files}
    items = [validate_finding_evidence(f, repo, file_by_path) for f in findings]

    counts = {
        "verified": 0,
        "partial_line_mismatch": 0,
        "missing_file": 0,
        "no_line_info": 0,
    }
    for item in items:
        status_key = item["evidence_status"]
        counts[status_key] = counts.get(status_key, 0) + 1

    return {
        "repository_id": repo.id,
        "commit_sha": repo.commit_sha or repo.branch,
        "total_checked": len(items),
        "verified_count": counts["verified"],
        "mismatch_count": counts["partial_line_mismatch"] + counts["missing_file"],
        "no_line_count": counts["no_line_info"],
        "items": items,
    }
