"""Read-only GitHub Pull Request Review: fetches changed files & diff and runs existing agents."""

from __future__ import annotations

import asyncio
import re
from typing import Any

from app.agents.bug_agent import run_bug_hunter_agent
from app.agents.review_agent import run_code_review_agent
from app.agents.security_agent import run_security_guardian_agent
from app.agents.state import OrchestratorState
from app.analysis.findings import validate_and_deduplicate_findings
from app.analysis.static_analysis import run_static_scanners
from app.core.redaction import redact_secrets
from app.ingestion.file_filter import detect_language
from app.ingestion.github import GitHubClient, parse_github_pr_url
from app.parsing.service import parse_source_file

_HUNK_RE = re.compile(r"^@@\s+-\d+(?:,\d+)?\s+\+(\d+)(?:,(\d+))?\s+@@")


def parse_changed_line_numbers(patch: str) -> set[int]:
    """Return the 1-based head-file line numbers added or modified in a unified diff patch."""
    changed: set[int] = set()
    if not patch:
        return changed
    current_line = 0
    in_hunk = False
    for line in patch.splitlines():
        m = _HUNK_RE.match(line)
        if m:
            current_line = int(m.group(1))
            in_hunk = True
            continue
        if not in_hunk:
            continue
        if line.startswith("+") and not line.startswith("+++"):
            changed.add(current_line)
            current_line += 1
        elif line.startswith("-") and not line.startswith("---"):
            continue
        else:
            current_line += 1
    return changed


def _reconstruct_added_lines(patch: str) -> str:
    """Fallback text from added diff lines when full head content is unavailable."""
    added = [
        line[1:]
        for line in (patch or "").splitlines()
        if line.startswith("+") and not line.startswith("+++")
    ]
    return "\n".join(added)


def _extract_hunk_context(content_text: str, changed_lines: set[int], context: int = 6) -> str:
    """Keep only changed hunk lines (+/- context) with original 1-based line numbers for LLM agents."""
    if not changed_lines:
        return ""
    lines = content_text.splitlines()
    keep: set[int] = set()
    for ln in changed_lines:
        for idx in range(max(1, ln - context), min(len(lines), ln + context) + 1):
            keep.add(idx)
    out: list[str] = []
    prev = 0
    for idx in sorted(keep):
        if prev and idx > prev + 1:
            out.append(f"... (unchanged lines {prev + 1}-{idx - 1} omitted) ...")
        out.append(f"{idx}: {lines[idx - 1]}")
        prev = idx
    return "\n".join(out)


def _overlaps_changed_hunk(
    line_start: int | None, line_end: int | None, changed_lines: set[int]
) -> bool:
    if not changed_lines or line_start is None:
        return False
    start = int(line_start)
    end = int(line_end or start)
    return any(ln in changed_lines for ln in range(start, end + 1))


async def review_github_pull_request(
    pr_url: str,
    *,
    preferred_provider: str = "auto",
    preferred_model: str | None = None,
    github_client: GitHubClient | None = None,
) -> dict[str, Any]:
    """Fetch only PR changed files + diff (read-only) and analyze them with existing agents."""
    owner, name, pr_number = parse_github_pr_url(pr_url)
    client = github_client or GitHubClient()
    pr_data = await client.fetch_pull_request_review_data(owner, name, pr_number)

    raw_changed = pr_data.get("changed_files") or []
    changed_files_out: list[dict[str, Any]] = []
    changed_lines_by_path: dict[str, set[int]] = {}
    agent_files: list[dict[str, Any]] = []

    for item in raw_changed:
        fp = str(item.get("file_path") or "")
        patch = str(item.get("patch") or "")
        changed_lines = parse_changed_line_numbers(patch)
        changed_lines_by_path[fp] = changed_lines

        changed_files_out.append(
            {
                "file_path": fp,
                "status": str(item.get("status") or "modified"),
                "additions": int(item.get("additions") or 0),
                "deletions": int(item.get("deletions") or 0),
                "patch_preview": redact_secrets(patch[:2500]),
            }
        )

        if item.get("status") == "removed":
            continue

        content_text = item.get("content_text")
        if content_text is None:
            content_text = _reconstruct_added_lines(patch)
        if not content_text.strip():
            continue

        lang = detect_language(fp)
        parsed = parse_source_file(fp, lang, content_text) or {}
        agent_files.append(
            {
                "file_path": fp,
                "language": lang,
                "line_count": len(content_text.splitlines()),
                "content_text": content_text,
                "symbols": {
                    "functions": parsed.get("functions") or [],
                    "classes": parsed.get("classes") or [],
                    "imports": parsed.get("imports") or [],
                },
            }
        )

    if not agent_files:
        additions_total = sum(cf["additions"] for cf in changed_files_out)
        deletions_total = sum(cf["deletions"] for cf in changed_files_out)
        return {
            "owner": pr_data["owner"],
            "name": pr_data["name"],
            "pr_number": pr_data["pr_number"],
            "title": pr_data["title"],
            "html_url": pr_data["html_url"],
            "state": pr_data["state"],
            "base_ref": pr_data["base_ref"],
            "head_ref": pr_data["head_ref"],
            "head_sha": pr_data["head_sha"],
            "review_summary": {
                "overview": (
                    f"Inspected {len(changed_files_out)} changed file(s) "
                    f"(+{additions_total}/-{deletions_total}); no analyzable source text remained."
                ),
                "risk_level": "low",
                "changed_files_count": len(changed_files_out),
                "additions_total": additions_total,
                "deletions_total": deletions_total,
                "in_diff_hunk_count": 0,
                "severity_counts": {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0},
                "highlights": [],
            },
            "changed_files": changed_files_out,
            "agent_summaries": [],
            "findings": [],
            "existing_findings": [],
        }

    static_signals, scanner_meta = await run_static_scanners(agent_files)
    allowed_paths = {f["file_path"] for f in agent_files}

    # Scope static signals and file text sent to LLM agents strictly to changed diff hunks
    # so LLM review/bug/security agents do not flag style opinions in unchanged code.
    scoped_static_signals = [
        sig
        for sig in static_signals
        if _overlaps_changed_hunk(
            sig.get("line_start"),
            sig.get("line_end"),
            changed_lines_by_path.get(str(sig.get("file_path") or ""), set()),
        )
    ]
    existing_static_signals = [
        sig
        for sig in static_signals
        if str(sig.get("file_path") or "") in allowed_paths
        and not _overlaps_changed_hunk(
            sig.get("line_start"),
            sig.get("line_end"),
            changed_lines_by_path.get(str(sig.get("file_path") or ""), set()),
        )
    ]

    llm_agent_files: list[dict[str, Any]] = []
    for af in agent_files:
        fp = af["file_path"]
        hunk_excerpt = _extract_hunk_context(
            af["content_text"], changed_lines_by_path.get(fp, set())
        )
        if not hunk_excerpt.strip():
            continue
        llm_agent_files.append({**af, "content_text": hunk_excerpt})

    base_state: OrchestratorState = {
        "job_id": f"pr-{owner}-{name}-{pr_number}",
        "repo_id": f"pr-{owner}-{name}",
        "user_id": "pr-review",
        "preferred_provider": preferred_provider,
        "preferred_model": preferred_model,
        "repo_metadata": {
            "owner": owner,
            "name": name,
            "branch": pr_data["head_ref"] or "HEAD",
            "pr_number": pr_number,
            "pr_title": pr_data["title"],
            "pr_scope": "Analyze ONLY the numbered changed lines in the PR diff hunks. Do NOT report style or refactoring opinions on unchanged lines.",
        },
        "files": llm_agent_files or agent_files,
        "dependency_edges": [],
        "static_signals": scoped_static_signals,
        "scanner_metadata": scanner_meta,
        "architecture_report": {},
        "findings": [],
        "agent_summaries": [],
        "warnings": [],
    }

    bug_res, sec_res, rev_res = await asyncio.gather(
        run_bug_hunter_agent(base_state),
        run_security_guardian_agent(base_state),
        run_code_review_agent(base_state),
    )

    raw_findings = (
        list(bug_res.get("findings") or [])
        + list(sec_res.get("findings") or [])
        + list(rev_res.get("findings") or [])
    )
    agent_summaries = (
        list(bug_res.get("agent_summaries") or [])
        + list(sec_res.get("agent_summaries") or [])
        + list(rev_res.get("agent_summaries") or [])
    )

    deduped = validate_and_deduplicate_findings(raw_findings)
    pr_findings: list[dict[str, Any]] = []
    existing_findings: list[dict[str, Any]] = []
    for f in deduped:
        fp = str(f.get("file_path") or "")
        if fp not in allowed_paths:
            continue
        ls = f.get("line_start")
        le = f.get("line_end") or ls
        hunk_lines = changed_lines_by_path.get(fp, set())
        in_diff_hunk = _overlaps_changed_hunk(ls, le, hunk_lines)
        formatted = {
            "agent": str(f.get("agent") or "agent"),
            "type": str(f.get("type") or "code_review"),
            "category": str(f.get("category") or "general"),
            "severity": str(f.get("severity") or "medium"),
            "title": str(f.get("title") or "Finding"),
            "description": str(f.get("description") or ""),
            "file_path": fp,
            "line_start": ls,
            "line_end": le,
            "in_diff_hunk": in_diff_hunk,
            "evidence": redact_secrets(str(f.get("evidence") or "")),
            "recommendation": redact_secrets(str(f.get("recommendation") or "")),
            "scanner_source": str(f.get("scanner_source") or "agent"),
            "rule_id": f.get("rule_id"),
        }
        if in_diff_hunk:
            pr_findings.append(formatted)
        else:
            existing_findings.append(formatted)

    # Also surface static scanner findings on unchanged lines in existing_findings
    existing_keys = {(ef["file_path"], ef["line_start"], ef["rule_id"]) for ef in existing_findings}
    for sig in existing_static_signals:
        fp = str(sig.get("file_path") or "")
        ls = sig.get("line_start")
        rule_id = sig.get("rule_id")
        if (fp, ls, rule_id) in existing_keys:
            continue
        existing_keys.add((fp, ls, rule_id))
        existing_findings.append(
            {
                "agent": str(sig.get("agent") or "static_analysis"),
                "type": str(sig.get("type") or "code_review"),
                "category": str(sig.get("category") or "lint_style"),
                "severity": str(sig.get("severity") or "low"),
                "title": str(sig.get("title") or "Existing static issue"),
                "description": str(sig.get("description") or ""),
                "file_path": fp,
                "line_start": ls,
                "line_end": sig.get("line_end") or ls,
                "in_diff_hunk": False,
                "evidence": redact_secrets(str(sig.get("evidence") or "")),
                "recommendation": redact_secrets(str(sig.get("recommendation") or "")),
                "scanner_source": str(sig.get("scanner_source") or "ruff"),
                "rule_id": rule_id,
            }
        )

    pr_findings.sort(key=lambda x: (x["file_path"], x["line_start"] or 0, x["severity"]))
    existing_findings.sort(key=lambda x: (x["file_path"], x["line_start"] or 0, x["severity"]))
    sev_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
    for pf in pr_findings:
        s = pf["severity"] if pf["severity"] in sev_counts else "medium"
        sev_counts[s] += 1
    in_hunk_count = sum(1 for pf in pr_findings if pf["in_diff_hunk"])
    additions_total = sum(cf["additions"] for cf in changed_files_out)
    deletions_total = sum(cf["deletions"] for cf in changed_files_out)
    if sev_counts["critical"] > 0:
        risk_level = "critical"
    elif sev_counts["high"] > 0:
        risk_level = "high"
    elif sev_counts["medium"] > 0:
        risk_level = "medium"
    else:
        risk_level = "low"

    highlights = [
        f"{pf['file_path']}:{pf['line_start'] or '?'} [{pf['severity']}] {pf['title']}"
        for pf in pr_findings[:5]
    ]
    overview = (
        f"Reviewed {len(changed_files_out)} changed file(s) (+{additions_total}/-{deletions_total} lines) "
        f"for PR #{pr_data['pr_number']} ({pr_data['base_ref']} <- {pr_data['head_ref']}). "
        f"Found {len(pr_findings)} finding(s) ({in_hunk_count} directly inside diff hunks); "
        f"overall risk assessed as {risk_level}."
    )
    review_summary = {
        "overview": overview,
        "risk_level": risk_level,
        "changed_files_count": len(changed_files_out),
        "additions_total": additions_total,
        "deletions_total": deletions_total,
        "in_diff_hunk_count": in_hunk_count,
        "severity_counts": sev_counts,
        "highlights": highlights,
    }
    return {
        "owner": pr_data["owner"],
        "name": pr_data["name"],
        "pr_number": pr_data["pr_number"],
        "title": pr_data["title"],
        "html_url": pr_data["html_url"],
        "state": pr_data["state"],
        "base_ref": pr_data["base_ref"],
        "head_ref": pr_data["head_ref"],
        "head_sha": pr_data["head_sha"],
        "review_summary": review_summary,
        "changed_files": changed_files_out,
        "agent_summaries": agent_summaries,
        "findings": pr_findings,
        "existing_findings": existing_findings,
    }
