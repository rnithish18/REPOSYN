"""VS Code extension endpoints for active file, code selection, and consented workspace analysis."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.bug_agent import _detect_deterministic_python_bugs
from app.agents.orchestrator import AGENT_NAMES, run_analysis_job_sync
from app.agents.prompts import (
    TEST_ARCHITECT_SYSTEM,
    UNTRUSTED_SECURITY_PREAMBLE,
    extract_json_object,
    wrap_untrusted_files,
)
from app.agents.review_agent import _detect_duplication_and_complexity
from app.agents.security_agent import _scan_python_security_ast
from app.agents.test_agent import (
    _build_deterministic_js_test,
    _build_deterministic_python_test,
    select_testable_targets,
)
from app.analysis.findings import validate_and_deduplicate_findings
from app.analysis.static_analysis import run_static_scanners
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.redaction import redact_secrets
from app.database.session import get_db
from app.ingestion.file_filter import (
    detect_language,
    evaluate_file_inclusion,
    sanitize_repo_path,
)
from app.ingestion.repository_loader import persist_parsed_files_and_graph
from app.models import AgentRun, AnalysisJob, Repository, User
from app.parsing.service import parse_source_file
from app.schemas.vscode import (
    VSCodeExplainResponse,
    VSCodeFileAnalysisResponse,
    VSCodeFileRequest,
    VSCodeTestsResponse,
    VSCodeWorkspaceAnalyzeRequest,
    VSCodeWorkspaceAnalyzeResponse,
)
from app.services.llm_provider import LLMProvider
from app.services.test_validation import validate_generated_test_syntax

router = APIRouter(prefix="/vscode", tags=["VS Code Extension"])


def _normalize_vscode_file(payload: VSCodeFileRequest) -> Tuple[str, str]:
    try:
        clean_path = sanitize_repo_path(payload.file_path.replace("\\", "/").lstrip("/"))
    except ValueError:
        clean_path = payload.file_path.replace("\\", "/").split("/")[-1] or "untitled.py"
    lang = (payload.language or detect_language(clean_path)).lower()
    if lang in ("typescriptreact", "typescript"):
        lang = "typescript"
    elif lang in ("javascriptreact", "javascript"):
        lang = "javascript"
    return clean_path, lang


async def _scan_single_file(
    clean_path: str, lang: str, content: str
) -> Tuple[Dict[str, Any] | None, List[Dict[str, Any]]]:
    symbols = parse_source_file(clean_path, lang, content)
    file_entry = {
        "file_path": clean_path,
        "language": lang,
        "content_text": content,
        "symbols_json": symbols,
    }
    static_signals, _meta = await run_static_scanners([file_entry])

    raw_findings: List[Dict[str, Any]] = []
    for sig in static_signals:
        raw_findings.append({**sig, "agent": sig.get("type", "static_analysis")})

    if lang == "python":
        for item in _detect_deterministic_python_bugs(clean_path, content):
            raw_findings.append(item.model_dump())
        for item in _scan_python_security_ast(clean_path, content):
            raw_findings.append(item.model_dump())
    elif lang in ("javascript", "typescript") and symbols:
        for warn in symbols.get("warnings", []):
            raw_findings.append(
                {
                    "agent": "bug_hunter",
                    "type": "parser_warning",
                    "category": "syntax_error",
                    "severity": "high",
                    "title": "JavaScript/TypeScript syntax error",
                    "description": str(warn.get("message") or "Syntax error"),
                    "file_path": clean_path,
                    "line_start": int(warn.get("line") or 1),
                    "line_end": int(warn.get("line") or 1),
                    "evidence": "",
                    "recommendation": "Fix syntax issue.",
                    "scanner_source": "tree_sitter",
                }
            )

    for item in _detect_duplication_and_complexity([file_entry]):
        raw_findings.append(item.model_dump())

    deduped = validate_and_deduplicate_findings(raw_findings, known_paths={clean_path})
    return symbols, deduped


@router.post("/analyze-file", response_model=VSCodeFileAnalysisResponse)
async def vscode_analyze_file(
    payload: VSCodeFileRequest,
    _user: User = Depends(get_current_user),
) -> VSCodeFileAnalysisResponse:
    """Analyze the active VS Code file across parsing, bugs, security, and code quality."""
    clean_path, lang = _normalize_vscode_file(payload)
    symbols, findings = await _scan_single_file(clean_path, lang, payload.content)
    return VSCodeFileAnalysisResponse(
        file_path=clean_path,
        language=lang,
        symbols=symbols,
        findings=findings,
        summary=f"Analyzed `{clean_path}` ({lang}): {len(findings)} finding(s) detected.",
    )


@router.post("/find-bugs", response_model=VSCodeFileAnalysisResponse)
async def vscode_find_bugs(
    payload: VSCodeFileRequest,
    _user: User = Depends(get_current_user),
) -> VSCodeFileAnalysisResponse:
    """Focus on potential logical defects, Ruff bug signals, and syntax issues."""
    clean_path, lang = _normalize_vscode_file(payload)
    symbols, findings = await _scan_single_file(clean_path, lang, payload.content)
    bug_findings = [f for f in findings if f["type"] in ("bug", "parser_warning", "security")]
    return VSCodeFileAnalysisResponse(
        file_path=clean_path,
        language=lang,
        symbols=symbols,
        findings=bug_findings,
        summary=f"Found {len(bug_findings)} potential bug or safety issue(s) in `{clean_path}`.",
    )


@router.post("/review-file", response_model=VSCodeFileAnalysisResponse)
async def vscode_review_file(
    payload: VSCodeFileRequest,
    _user: User = Depends(get_current_user),
) -> VSCodeFileAnalysisResponse:
    """Review code readability, complexity, naming, and maintainability for the active file."""
    clean_path, lang = _normalize_vscode_file(payload)
    symbols, findings = await _scan_single_file(clean_path, lang, payload.content)
    review_findings = [f for f in findings if f["type"] == "code_review"]
    return VSCodeFileAnalysisResponse(
        file_path=clean_path,
        language=lang,
        symbols=symbols,
        findings=review_findings,
        summary=f"Generated {len(review_findings)} code quality recommendation(s) for `{clean_path}`.",
    )


@router.post("/explain", response_model=VSCodeExplainResponse)
async def vscode_explain_code(
    payload: VSCodeFileRequest,
    user: User = Depends(get_current_user),
) -> VSCodeExplainResponse:
    """Explain the selected code snippet or active file using AST context and optional LLM."""
    clean_path, lang = _normalize_vscode_file(payload)
    symbols = parse_source_file(clean_path, lang, payload.content)
    snippet = redact_secrets((payload.selection or payload.content)[:12000])

    classes = [c.get("name", "") for c in (symbols or {}).get("classes", [])]
    funcs = [f.get("name", "") for f in (symbols or {}).get("functions", [])]
    imports = [i.get("module", "") for i in (symbols or {}).get("imports", [])]

    llm = LLMProvider()
    sys_prompt = (
        "You are REPOSYN, explaining developer code accurately and concisely.\n"
        + UNTRUSTED_SECURITY_PREAMBLE.replace("Return ONLY valid JSON matching the requested schema.", "")
    )
    user_prompt = (
        f"Explain what this {lang} code from `{clean_path}` does, its inputs/outputs, and any notable edge cases.\n"
        f"<untrusted_repository_context>\n{snippet}\n</untrusted_repository_context>"
    )
    llm_res = await llm.generate(
        system_prompt=sys_prompt,
        user_prompt=user_prompt,
        preferred_provider=user.preferred_provider,
        preferred_model=user.preferred_model,
    )

    if llm_res.used_live_llm and llm_res.content:
        explanation = llm_res.content
    else:
        lines_count = len(snippet.splitlines())
        explanation = (
            f"Live LLM inference is not configured (`GROQ_API_KEY` or local Ollama). "
            f"Structural summary for `{clean_path}` ({lang}, {lines_count} lines selected):\n"
            f"- Classes: {', '.join(classes) if classes else 'none'}\n"
            f"- Functions: {', '.join(funcs) if funcs else 'none'}\n"
            f"- Imports: {', '.join(imports) if imports else 'none'}"
        )

    return VSCodeExplainResponse(
        file_path=clean_path,
        language=lang,
        explanation=explanation,
        symbols=symbols,
        provider_used=llm_res.provider_used,
        model_used=llm_res.model_used,
    )


@router.post("/generate-tests", response_model=VSCodeTestsResponse)
async def vscode_generate_tests(
    payload: VSCodeFileRequest,
    user: User = Depends(get_current_user),
) -> VSCodeTestsResponse:
    """Generate syntax-validated pytest or Vitest unit tests for the active VS Code file."""
    clean_path, lang = _normalize_vscode_file(payload)
    symbols = parse_source_file(clean_path, lang, payload.content)
    file_entry = {
        "file_path": clean_path,
        "language": lang,
        "content_text": payload.content,
        "symbols_json": symbols,
    }
    targets = select_testable_targets([file_entry], max_targets=4)

    tests: List[Dict[str, Any]] = []
    provider_used = "deterministic_only"

    if targets:
        llm = LLMProvider()
        context = wrap_untrusted_files([file_entry], max_chars=9000)
        prompt = (
            "Generate unit tests for these functions:\n"
            + "\n".join(f"- {fn['name']}({', '.join(fn.get('args', []))})" for _fp, _l, fn in targets)
            + f"\n\n{context}"
        )
        llm_res = await llm.generate(
            system_prompt=TEST_ARCHITECT_SYSTEM,
            user_prompt=prompt,
            preferred_provider=user.preferred_provider,
            preferred_model=user.preferred_model,
        )
        if llm_res.used_live_llm and llm_res.content:
            provider_used = llm_res.provider_used
            parsed = extract_json_object(llm_res.content)
            if parsed and isinstance(parsed.get("tests"), list):
                for raw in parsed["tests"]:
                    if not isinstance(raw, dict):
                        continue
                    code = str(raw.get("test_code") or "")
                    t_lang = str(raw.get("language") or lang)
                    v_status, v_err = validate_generated_test_syntax(code, t_lang)
                    tests.append(
                        {
                            "file_path": clean_path,
                            "function_name": str(raw.get("function_name") or targets[0][2]["name"]),
                            "framework": raw.get("framework") or ("pytest" if t_lang == "python" else "vitest"),
                            "language": t_lang,
                            "test_code": code,
                            "edge_cases": raw.get("edge_cases") or [],
                            "validation_status": v_status,
                            "validation_error": v_err,
                        }
                    )

    if not tests and targets:
        for fp, t_lang, fn in targets:
            item = (
                _build_deterministic_python_test(fp, fn)
                if t_lang == "python"
                else _build_deterministic_js_test(fp, fn)
            )
            tests.append(item.model_dump())

    return VSCodeTestsResponse(
        file_path=clean_path,
        language=lang,
        tests=tests,
        provider_used=provider_used,
    )


@router.post(
    "/analyze-workspace",
    response_model=VSCodeWorkspaceAnalyzeResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def vscode_analyze_workspace(
    payload: VSCodeWorkspaceAnalyzeRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VSCodeWorkspaceAnalyzeResponse:
    """Persist explicitly consented VS Code workspace files and trigger full 5-agent analysis."""
    if not payload.consent_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "CONSENT_REQUIRED",
                "message": "Explicit user consent is required before uploading workspace files.",
            },
        )

    settings = get_settings()
    ws_slug = "".join(c if c.isalnum() or c in "-_" else "-" for c in payload.workspace_name.strip())[:80] or "workspace"

    accepted: List[Tuple[str, str, str]] = []
    skipped: Dict[str, int] = {}
    total_bytes = 0

    for item in payload.files:
        raw_bytes = item.content.encode("utf-8", errors="replace")
        decision = evaluate_file_inclusion(
            item.file_path,
            len(raw_bytes),
            max_file_size_bytes=settings.max_file_size_bytes,
        )
        if not decision.included:
            skipped[decision.reason] = skipped.get(decision.reason, 0) + 1
            continue
        if len(accepted) >= settings.max_repo_files:
            skipped["file_count_limit"] = skipped.get("file_count_limit", 0) + 1
            continue
        if total_bytes + len(raw_bytes) > settings.max_total_repo_bytes:
            skipped["total_size_limit"] = skipped.get("total_size_limit", 0) + 1
            continue
        clean_path = sanitize_repo_path(item.file_path)
        accepted.append((clean_path, decision.language, item.content))
        total_bytes += len(raw_bytes)

    repo = db.scalar(
        select(Repository).where(
            Repository.user_id == user.id,
            Repository.owner == "vscode-workspace",
            Repository.name == ws_slug,
            Repository.branch == "local",
        )
    )
    if repo is None:
        repo = Repository(
            user_id=user.id,
            repo_url=f"vscode://workspace/{ws_slug}",
            name=ws_slug,
            owner="vscode-workspace",
            branch="local",
            default_branch="local",
            available_branches_json=["local"],
            description="Uploaded explicitly from VS Code workspace",
            source_type="vscode_workspace",
            indexing_status="indexing",
        )
        db.add(repo)
        db.flush()

    persist_parsed_files_and_graph(
        db,
        repo,
        accepted,
        commit_sha="workspace",
        skipped_counts=skipped,
    )

    options_dict = {
        "bug_detection": True,
        "security_analysis": True,
        "code_review": True,
        "test_generation": True,
    }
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

    return VSCodeWorkspaceAnalyzeResponse(
        repository_id=repo.id,
        job_id=job.id,
        status="queued",
        files_indexed=len(accepted),
        files_skipped=sum(skipped.values()),
        message="Workspace indexed safely and multi-agent analysis started.",
    )
