"""Agent 5: Code Review Agent."""

from __future__ import annotations

import hashlib
import logging
import time
from typing import Any

from pydantic import ValidationError

from app.agents.prompts import (
    CODE_REVIEW_SYSTEM,
    extract_json_object,
    wrap_untrusted_files,
)
from app.agents.state import AgentExecutionSummary, AgentFindingItem, OrchestratorState
from app.core.redaction import redact_secrets
from app.services.llm_provider import LLMProvider

logger = logging.getLogger(__name__)


def _detect_duplication_and_complexity(files: list[dict[str, Any]]) -> list[AgentFindingItem]:
    """Deterministically inspect complexity, missing docstrings, long functions, and duplicate blocks."""
    findings: list[AgentFindingItem] = []
    block_occurrences: dict[str, list[tuple[str, int]]] = {}

    for f in files:
        fp = f["file_path"]
        lang = f.get("language", "")
        content = f.get("content_text", "")
        if lang not in ("python", "javascript", "typescript"):
            continue

        lines = content.splitlines()
        sym = f.get("symbols_json") or {}

        # 1. Complexity and parameter count checks on parsed functions/methods
        all_funcs = list(sym.get("functions", []))
        for cls in sym.get("classes", []):
            for method in cls.get("methods", []):
                all_funcs.append({**method, "name": f"{cls['name']}.{method['name']}"})

        for fn in all_funcs:
            fn_name = str(fn.get("name") or "")
            line_start = int(fn.get("line_start") or 1)
            line_end = int(fn.get("line_end") or line_start)
            complexity = int(fn.get("complexity") or 1)
            span = line_end - line_start + 1
            args = [a for a in (fn.get("args") or []) if a not in ("self", "cls")]

            if complexity >= 8:
                findings.append(
                    AgentFindingItem(
                        agent="code_review",
                        type="code_review",
                        category="complexity",
                        severity="medium",
                        title=f"High branching complexity ({complexity}) in `{fn_name}`",
                        description=(
                            f"`{fn_name}` has estimated cyclomatic complexity {complexity} across {span} lines, "
                            "making unit testing and maintenance harder."
                        ),
                        file_path=fp,
                        line_start=line_start,
                        line_end=line_end,
                        evidence=redact_secrets(lines[line_start - 1].strip() if line_start <= len(lines) else ""),
                        recommendation="Extract cohesive helper functions and use early returns to flatten nesting.",
                        scanner_source="ast_review",
                        rule_id="REV_HIGH_COMPLEXITY",
                        confidence=0.9,
                        verification_status="needs_review",
                    )
                )
            elif len(args) >= 6:
                findings.append(
                    AgentFindingItem(
                        agent="code_review",
                        type="code_review",
                        category="maintainability",
                        severity="low",
                        title=f"Long parameter list ({len(args)} params) in `{fn_name}`",
                        description=f"`{fn_name}` accepts {len(args)} parameters, increasing call-site fragility.",
                        file_path=fp,
                        line_start=line_start,
                        line_end=line_start,
                        evidence=redact_secrets(lines[line_start - 1].strip() if line_start <= len(lines) else ""),
                        recommendation="Group related parameters into a typed configuration/request dataclass or schema.",
                        scanner_source="ast_review",
                        rule_id="REV_TOO_MANY_ARGS",
                        confidence=0.85,
                        verification_status="needs_review",
                    )
                )

            if (
                lang == "python"
                and not fn_name.startswith("_")
                and span >= 15
                and not fn.get("docstring")
            ):
                findings.append(
                    AgentFindingItem(
                        agent="code_review",
                        type="code_review",
                        category="documentation",
                        severity="info",
                        title=f"Public function `{fn_name}` lacks a docstring",
                        description=f"`{fn_name}` spans {span} lines without a docstring describing contract or edge cases.",
                        file_path=fp,
                        line_start=line_start,
                        line_end=line_start,
                        evidence=redact_secrets(lines[line_start - 1].strip() if line_start <= len(lines) else ""),
                        recommendation="Add a concise docstring summarizing inputs, return value, and raised exceptions.",
                        scanner_source="ast_review",
                        rule_id="REV_MISSING_DOCSTRING",
                        confidence=0.8,
                        verification_status="needs_review",
                    )
                )

        # 2. Sliding 6-line normalized duplicate block detection across files
        non_empty = [
            (idx + 1, line.strip())
            for idx, line in enumerate(lines)
            if line.strip() and not line.strip().startswith(("#", "//", "import ", "from "))
        ]
        for i in range(max(0, len(non_empty) - 5)):
            window = "\n".join(item[1] for item in non_empty[i : i + 6])
            if len(window) < 90:
                continue
            digest = hashlib.sha256(window.encode("utf-8")).hexdigest()[:16]
            block_occurrences.setdefault(digest, []).append((fp, non_empty[i][0]))

    seen_dup_pairs: set[tuple[str, str]] = set()
    for locs in block_occurrences.values():
        if len(locs) >= 2:
            distinct_locs = []
            for fp, ln in locs:
                if not any(fp == existing_fp and abs(ln - existing_ln) < 6 for existing_fp, existing_ln in distinct_locs):
                    distinct_locs.append((fp, ln))
            if len(distinct_locs) >= 2:
                first_fp, first_ln = distinct_locs[0]
                second_fp, second_ln = distinct_locs[1]
                pair_key = (first_fp, second_fp)
                if pair_key in seen_dup_pairs:
                    continue
                seen_dup_pairs.add(pair_key)
                findings.append(
                    AgentFindingItem(
                        agent="code_review",
                        type="code_review",
                        category="duplication",
                        severity="low",
                        title="Duplicated multi-line logic block detected",
                        description=(
                            f"Similar 6+ line code block appears at `{first_fp}:{first_ln}` "
                            f"and `{second_fp}:{second_ln}`."
                        ),
                        file_path=first_fp,
                        line_start=first_ln,
                        line_end=first_ln + 5,
                        evidence=f"Repeated at {second_fp}:{second_ln}",
                        recommendation="Extract the shared logic into a reusable helper function.",
                        scanner_source="ast_review",
                        rule_id="REV_DUPLICATE_BLOCK",
                        confidence=0.82,
                        verification_status="needs_review",
                    )
                )

    return findings


async def run_code_review_agent(state: OrchestratorState) -> dict[str, Any]:
    """Analyze readability, duplication, complexity, naming, docs, and performance opportunities."""
    t0 = time.perf_counter()
    options = state.get("options") or {}
    if not options.get("code_review", True):
        summary = AgentExecutionSummary(
            agent_name="code_review",
            status="skipped",
            summary_text="Code review disabled in analysis options.",
        )
        return {"agent_summaries": [summary.model_dump()]}

    files = state.get("files", [])
    known_paths = {f["file_path"] for f in files}
    findings: list[AgentFindingItem] = []

    # 1. Include deterministic lint/style signals (Ruff) + structural AST review
    for sig in state.get("static_signals", []):
        if sig.get("type") == "code_review":
            try:
                findings.append(AgentFindingItem(**{**sig, "agent": "code_review"}))
            except (ValidationError, TypeError, ValueError) as exc:
                logger.debug("Skipping invalid code review signal: %s", exc)
                continue

    findings.extend(_detect_duplication_and_complexity(files))

    provider_mode = "deterministic_only"
    model_used = None
    warnings: list[str] = []
    review_summary_text = f"Generated {len(findings)} maintainability and code quality recommendation(s)."

    code_files = [f for f in files if f.get("language") in ("python", "javascript", "typescript")]
    if code_files:
        llm = LLMProvider()
        context = wrap_untrusted_files(code_files, max_chars=14000)
        prompt = (
            f"Deterministic quality findings already surfaced: {len(findings)}.\n"
            f"Review these files for readability, naming, modularity, and performance opportunities:\n"
            f"{context}"
        )
        llm_res = await llm.generate(
            system_prompt=CODE_REVIEW_SYSTEM,
            user_prompt=prompt,
            preferred_provider=state.get("preferred_provider", "auto"),
            preferred_model=state.get("preferred_model"),
        )
        if llm_res.used_live_llm and llm_res.content:
            provider_mode = llm_res.provider_used
            model_used = llm_res.model_used
            parsed = extract_json_object(llm_res.content)
            if parsed and isinstance(parsed.get("findings"), list):
                if parsed.get("summary"):
                    review_summary_text = str(parsed["summary"])[:500]
                for raw in parsed["findings"]:
                    if not isinstance(raw, dict):
                        continue
                    fp = str(raw.get("file_path") or "")
                    if fp not in known_paths:
                        continue
                    try:
                        findings.append(
                            AgentFindingItem(
                                agent="code_review",
                                type="code_review",
                                category=str(raw.get("category") or "maintainability"),
                                severity=raw.get("severity") or "low",
                                title=str(raw.get("title") or "Code quality suggestion"),
                                description=str(raw.get("description") or ""),
                                file_path=fp,
                                line_start=raw.get("line_start"),
                                line_end=raw.get("line_end"),
                                evidence=redact_secrets(str(raw.get("evidence") or "")),
                                recommendation=str(raw.get("recommendation") or ""),
                                scanner_source="llm_code_review",
                                confidence=float(raw.get("confidence") or 0.65),
                                verification_status="needs_review",
                            )
                        )
                    except (ValidationError, TypeError, ValueError) as exc:
                        logger.debug("Skipping invalid LLM review finding: %s", exc)
                        continue
            else:
                warnings.append("Code Review LLM JSON invalid; retaining deterministic review recommendations.")

    duration_ms = int((time.perf_counter() - t0) * 1000)
    summary = AgentExecutionSummary(
        agent_name="code_review",
        status="completed_with_warnings" if warnings else "completed",
        provider_mode=provider_mode,
        model_used=model_used,
        duration_ms=duration_ms,
        summary_text=review_summary_text,
        metrics={"recommendation_count": len(findings)},
    )
    return {
        "findings": [item.model_dump() for item in findings],
        "agent_summaries": [summary.model_dump()],
        "warnings": warnings,
    }
