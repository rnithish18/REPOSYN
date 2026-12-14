"""Agent 2: Bug Hunter Agent."""

from __future__ import annotations

import ast
import logging
import re
import time
from typing import Any

from pydantic import ValidationError

from app.agents.prompts import (
    BUG_HUNTER_SYSTEM,
    extract_json_object,
    wrap_untrusted_files,
)
from app.agents.state import AgentExecutionSummary, AgentFindingItem, OrchestratorState
from app.core.redaction import redact_secrets
from app.services.llm_provider import LLMProvider

logger = logging.getLogger(__name__)


def _detect_deterministic_python_bugs(file_path: str, source: str) -> list[AgentFindingItem]:
    """Detect high-signal deterministic Python bug patterns via AST without false claims."""
    items: list[AgentFindingItem] = []
    try:
        tree = ast.parse(source, filename=file_path)
    except SyntaxError as exc:
        items.append(
            AgentFindingItem(
                agent="bug_hunter",
                type="parser_warning",
                category="syntax_error",
                severity="high",
                title="Python syntax error prevents execution",
                description=f"Python AST failed to parse `{file_path}`: {exc.msg}.",
                file_path=file_path,
                line_start=exc.lineno or 1,
                line_end=exc.lineno or 1,
                evidence=redact_secrets((exc.text or "").strip()),
                recommendation="Fix the syntax error before running tests or deploying.",
                scanner_source="python_ast",
                rule_id="PY_SYNTAX_ERROR",
                confidence=1.0,
                verification_status="confirmed",
            )
        )
        return items

    lines = source.splitlines()
    for node in ast.walk(tree):
        # 1. Mutable default argument (list, dict, set)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            all_defaults = list(node.args.defaults) + [
                d for d in node.args.kw_defaults if d is not None
            ]
            for default in all_defaults:
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    ln = node.lineno
                    snippet = lines[ln - 1].strip() if 0 < ln <= len(lines) else ""
                    items.append(
                        AgentFindingItem(
                            agent="bug_hunter",
                            type="bug",
                            category="mutable_default_argument",
                            severity="medium",
                            title=f"Mutable default argument in `{node.name}`",
                            description=(
                                f"Function `{node.name}` uses a mutable literal default argument. "
                                "In Python, default mutable objects are shared across calls and can leak state."
                            ),
                            file_path=file_path,
                            line_start=ln,
                            line_end=ln,
                            evidence=redact_secrets(snippet),
                            reproduction_scenario=f"Call `{node.name}()` twice without passing the defaulted argument and observe state persisting between calls.",
                            recommendation="Default the parameter to `None` and initialize a fresh container inside the function body.",
                            scanner_source="python_ast",
                            rule_id="B006_MUTABLE_DEFAULT",
                            confidence=0.92,
                            verification_status="needs_review",
                        )
                    )
                    break

        # 2. Bare except catching KeyboardInterrupt / SystemExit
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            ln = node.lineno
            snippet = lines[ln - 1].strip() if 0 < ln <= len(lines) else "except:"
            items.append(
                AgentFindingItem(
                    agent="bug_hunter",
                    type="bug",
                    category="broad_exception_handling",
                    severity="medium",
                    title="Bare `except:` suppresses all exceptions including SystemExit",
                    description="Catching bare `except:` intercepts `KeyboardInterrupt`, `SystemExit`, and unexpected runtime bugs.",
                    file_path=file_path,
                    line_start=ln,
                    line_end=node.end_lineno or ln,
                    evidence=redact_secrets(snippet),
                    recommendation="Catch specific exception types or `except Exception as exc:` and log or handle explicitly.",
                    scanner_source="python_ast",
                    rule_id="E722_BARE_EXCEPT",
                    confidence=0.95,
                    verification_status="needs_review",
                )
            )

        # 3. Comparing against None/bool using == instead of `is`
        if isinstance(node, ast.Compare):
            for op, comp in zip(node.ops, node.comparators):
                if isinstance(op, (ast.Eq, ast.NotEq)) and isinstance(comp, ast.Constant) and comp.value is None:
                    ln = node.lineno
                    snippet = lines[ln - 1].strip() if 0 < ln <= len(lines) else ""
                    items.append(
                        AgentFindingItem(
                            agent="bug_hunter",
                            type="bug",
                            category="none_identity_check",
                            severity="low",
                            title="Equality comparison to `None` instead of identity check",
                            description="Using `== None` or `!= None` invokes custom `__eq__` methods and can misbehave on proxy objects.",
                            file_path=file_path,
                            line_start=ln,
                            line_end=ln,
                            evidence=redact_secrets(snippet),
                            recommendation="Use `is None` or `is not None`.",
                            scanner_source="python_ast",
                            rule_id="E711_NONE_COMPARISON",
                            confidence=0.88,
                            verification_status="needs_review",
                        )
                    )
    return items


def _is_escaped_html_false_positive(
    title: str,
    description: str,
    source_text: str,
    line_start: int | None,
    line_end: int | None,
) -> bool:
    """Suppress LLM XSS/HTML-injection false positives when cited template lines already call escapeHtml()."""
    combined = f"{title} {description}".lower()
    if not any(tok in combined for tok in ("xss", "html injection", "unescaped html")):
        return False
    if "escapeHtml(" not in source_text:
        return False
    lines = source_text.splitlines()
    if not lines:
        return False
    lo = max(1, int(line_start or 1))
    hi = min(len(lines), int(line_end or lo))
    excerpt = "\n".join(lines[lo - 1 : hi])
    if "escapeHtml(" not in excerpt:
        return False
    # If every ${...} interpolation in the excerpt is either escapeHtml(...) or a safe class/ternary
    # that itself wraps escapeHtml(...) and contains no raw innerHTML/dangerouslySetInnerHTML, it's safe.
    if "innerHTML" in excerpt or "dangerouslySetInnerHTML" in excerpt:
        return False
    raw_exprs = re.findall(r"\$\{([^}]+)\}", excerpt)
    for expr in raw_exprs:
        e = expr.strip()
        if "escapeHtml(" in e or e in {"sevClass", "cards", "bodyHtml"}:
            continue
        return False
    return True


async def run_bug_hunter_agent(state: OrchestratorState) -> dict[str, Any]:
    """Investigate potential bugs from AST patterns, static signals, and optional LLM review."""
    t0 = time.perf_counter()
    options = state.get("options") or {}
    if not options.get("bug_detection", True):
        summary = AgentExecutionSummary(
            agent_name="bug_hunter",
            status="skipped",
            summary_text="Bug detection disabled in analysis options.",
        )
        return {"agent_summaries": [summary.model_dump()]}

    files = state.get("files", [])
    known_paths = {f["file_path"] for f in files}
    findings: list[AgentFindingItem] = []

    # 1. Consume deterministic bug-category signals from static scans
    for sig in state.get("static_signals", []):
        if sig.get("type") == "bug":
            try:
                findings.append(AgentFindingItem(**{**sig, "agent": "bug_hunter"}))
            except (ValidationError, TypeError, ValueError) as exc:
                logger.debug("Skipping invalid bug signal: %s", exc)
                continue

    # 2. Run AST deterministic defect checks & JS syntax warning checks
    for f in files:
        lang = f.get("language")
        if lang == "python":
            findings.extend(_detect_deterministic_python_bugs(f["file_path"], f.get("content_text", "")))
        elif lang in ("javascript", "typescript"):
            for warn in (f.get("symbols_json") or {}).get("warnings", []):
                findings.append(
                    AgentFindingItem(
                        agent="bug_hunter",
                        type="parser_warning",
                        category="syntax_error",
                        severity="high",
                        title="JavaScript/TypeScript syntax error detected",
                        description=f"Tree-sitter reported a syntax issue: {warn.get('message', 'syntax error')}.",
                        file_path=f["file_path"],
                        line_start=int(warn.get("line") or 1),
                        line_end=int(warn.get("line") or 1),
                        evidence="",
                        recommendation="Resolve the syntax error so modules parse and bundle cleanly.",
                        scanner_source="tree_sitter",
                        rule_id="JS_SYNTAX_ERROR",
                        confidence=0.95,
                        verification_status="confirmed",
                    )
                )

    provider_mode = "deterministic_only"
    model_used = None
    warnings: list[str] = []

    code_files = [f for f in files if f.get("language") in ("python", "javascript", "typescript")]
    files_by_path = {f["file_path"]: f.get("content_text", "") for f in files}
    if code_files:
        llm = LLMProvider()
        context = wrap_untrusted_files(code_files, max_chars=7500)
        static_summary = [
            {
                "file_path": s.file_path,
                "line_start": s.line_start,
                "title": s.title,
                "rule_id": s.rule_id,
            }
            for s in findings[:15]
        ]
        prompt = (
            f"Static/AST signals already observed: {static_summary}\n\n"
            f"Analyze the following source files for additional logical, boundary, null/None, or exception bugs:\n"
            f"{context}"
        )
        llm_res = await llm.generate(
            system_prompt=BUG_HUNTER_SYSTEM,
            user_prompt=prompt,
            preferred_provider=state.get("preferred_provider", "auto"),
            preferred_model=state.get("preferred_model"),
        )
        if llm_res.used_live_llm and llm_res.content:
            provider_mode = llm_res.provider_used
            model_used = llm_res.model_used
            parsed = extract_json_object(llm_res.content)
            if parsed and isinstance(parsed.get("findings"), list):
                for raw in parsed["findings"]:
                    if not isinstance(raw, dict):
                        continue
                    fp = str(raw.get("file_path") or "")
                    if fp not in known_paths:
                        continue
                    title_str = str(raw.get("title") or "Potential bug")
                    desc_str = str(raw.get("description") or "")
                    if _is_escaped_html_false_positive(
                        title_str,
                        desc_str,
                        files_by_path.get(fp, ""),
                        raw.get("line_start"),
                        raw.get("line_end"),
                    ):
                        continue
                    try:
                        findings.append(
                            AgentFindingItem(
                                agent="bug_hunter",
                                type="bug",
                                category=str(raw.get("category") or "logic_defect"),
                                severity=raw.get("severity") or "medium",
                                title=title_str,
                                description=desc_str,
                                file_path=fp,
                                line_start=raw.get("line_start"),
                                line_end=raw.get("line_end"),
                                evidence=redact_secrets(str(raw.get("evidence") or "")),
                                reproduction_scenario=raw.get("reproduction_scenario"),
                                recommendation=str(raw.get("recommendation") or ""),
                                scanner_source="llm_bug_hunter",
                                confidence=float(raw.get("confidence") or 0.65),
                                verification_status="needs_review",
                            )
                        )
                    except (ValidationError, TypeError, ValueError) as exc:
                        logger.debug("Skipping invalid LLM bug finding: %s", exc)
                        continue
            else:
                warnings.append("Bug Hunter LLM response could not be parsed cleanly; deterministic findings retained.")

    duration_ms = int((time.perf_counter() - t0) * 1000)
    summary = AgentExecutionSummary(
        agent_name="bug_hunter",
        status="completed_with_warnings" if warnings else "completed",
        provider_mode=provider_mode,
        model_used=model_used,
        duration_ms=duration_ms,
        summary_text=f"Identified {len(findings)} potential bug/syntax finding(s).",
        metrics={"finding_count": len(findings)},
    )
    return {
        "findings": [item.model_dump() for item in findings],
        "agent_summaries": [summary.model_dump()],
        "warnings": warnings,
    }
