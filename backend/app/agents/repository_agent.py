"""Agent 1: Repository Intelligence Agent."""

from __future__ import annotations

import time
from typing import Any

from pydantic import ValidationError

from app.agents.prompts import (
    REPO_INTEL_SYSTEM,
    extract_json_object,
    wrap_untrusted_files,
)
from app.agents.state import (
    AgentExecutionSummary,
    OrchestratorState,
    RepositoryIntelligenceResult,
)
from app.services.llm_provider import LLMProvider


async def run_repository_intelligence_agent(state: OrchestratorState) -> dict[str, Any]:
    """Build architecture overview, module descriptions, entry points, and dependency map."""
    t0 = time.perf_counter()
    files = state.get("files", [])
    repo_meta = state.get("repo_metadata", {})
    edges = state.get("dependency_edges", [])
    code_summary = repo_meta.get("code_summary") or {}
    dep_summary = repo_meta.get("dependency_summary") or {}

    module_descriptions: list[dict[str, str]] = []
    evidence_refs: list[str] = []
    for f in files[:25]:
        sym = f.get("symbols_json") or {}
        classes = [c.get("name", "") for c in sym.get("classes", [])]
        funcs = [fn.get("name", "") for fn in sym.get("functions", [])]
        doc = sym.get("module_docstring")
        desc_parts = []
        if doc:
            desc_parts.append(str(doc).splitlines()[0][:140])
        if classes:
            desc_parts.append(f"Classes: {', '.join(classes[:5])}")
        if funcs:
            desc_parts.append(f"Functions: {', '.join(funcs[:6])}")
        purpose = "; ".join(desc_parts) or f"{f.get('language', 'text')} module ({f.get('line_count', 0)} lines)"
        module_descriptions.append({"file_path": f["file_path"], "purpose": purpose})
        evidence_refs.append(f"{f['file_path']}:1-{max(1, int(f.get('line_count', 1)))}")

    entry_points = list(code_summary.get("entry_points") or [])
    external_pkgs = [
        f"{p['name']} ({p['import_count']} imports)"
        for p in (dep_summary.get("external_packages") or [])[:10]
    ]

    deterministic_result = RepositoryIntelligenceResult(
        overview=(
            f"{repo_meta.get('owner', '')}/{repo_meta.get('name', '')} on branch "
            f"`{repo_meta.get('branch', 'main')}` contains {len(files)} indexed files, "
            f"{code_summary.get('total_classes', 0)} classes, and "
            f"{code_summary.get('total_functions', 0)} functions/methods."
        ),
        architecture_summary=(
            f"Identified {len(entry_points)} entry-point candidate(s) "
            f"({', '.join(entry_points) if entry_points else 'none detected'}), "
            f"{dep_summary.get('internal_edge_count', len(edges))} internal module dependencies, "
            f"and {dep_summary.get('cycle_count', 0)} import cycle(s)."
        ),
        entry_points=entry_points,
        module_descriptions=module_descriptions,
        key_dependencies=external_pkgs,
        evidence_references=evidence_refs[:15],
    )

    provider_mode = "deterministic_only"
    model_used = None
    warnings: list[str] = []

    if files:
        llm = LLMProvider()
        context = wrap_untrusted_files(files, max_chars=12000)
        prompt = (
            f"Repository: {repo_meta.get('owner')}/{repo_meta.get('name')} (branch {repo_meta.get('branch')})\n"
            f"Entry points detected: {entry_points}\n"
            f"External packages: {external_pkgs}\n"
            f"Internal edges: {[(e['source_file'], e['target_file']) for e in edges[:20] if e.get('relation') != 'external_package']}\n\n"
            f"{context}"
        )
        llm_res = await llm.generate(
            system_prompt=REPO_INTEL_SYSTEM,
            user_prompt=prompt,
            preferred_provider=state.get("preferred_provider", "auto"),
            preferred_model=state.get("preferred_model"),
        )
        if llm_res.used_live_llm and llm_res.content:
            provider_mode = llm_res.provider_used
            model_used = llm_res.model_used
            parsed = extract_json_object(llm_res.content)
            if parsed:
                try:
                    valid = RepositoryIntelligenceResult(**parsed)
                    deterministic_result = valid
                except (ValidationError, TypeError, ValueError):
                    warnings.append("Repository Intelligence LLM JSON fell back to deterministic AST summary.")
            else:
                warnings.append("Repository Intelligence LLM output was not valid JSON; using deterministic summary.")

    duration_ms = int((time.perf_counter() - t0) * 1000)
    summary = AgentExecutionSummary(
        agent_name="repository_intelligence",
        status="completed_with_warnings" if warnings else "completed",
        provider_mode=provider_mode,
        model_used=model_used,
        duration_ms=duration_ms,
        summary_text=deterministic_result.overview,
        metrics={
            "files_analyzed": len(files),
            "entry_points": len(deterministic_result.entry_points),
            "modules_described": len(deterministic_result.module_descriptions),
        },
    )

    return {
        "architecture_report": deterministic_result.model_dump(),
        "agent_summaries": [summary.model_dump()],
        "warnings": warnings,
    }
