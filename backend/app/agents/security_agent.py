"""Agent 3: Security Guardian Agent."""

from __future__ import annotations

import ast
import logging
import time
from typing import Any

from pydantic import ValidationError

from app.agents.prompts import (
    SECURITY_GUARDIAN_SYSTEM,
    extract_json_object,
    wrap_untrusted_files,
)
from app.agents.state import AgentExecutionSummary, AgentFindingItem, OrchestratorState
from app.core.redaction import redact_secrets
from app.services.llm_provider import LLMProvider

logger = logging.getLogger(__name__)


def _scan_python_security_ast(file_path: str, source: str) -> list[AgentFindingItem]:
    """Deterministic AST check for high-risk Python calls (supplementing Bandit/Semgrep)."""
    items: list[AgentFindingItem] = []
    try:
        tree = ast.parse(source, filename=file_path)
    except SyntaxError:
        return items

    lines = source.splitlines()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn_name = ""
            if isinstance(node.func, ast.Name):
                fn_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                owner = node.func.value.id if isinstance(node.func.value, ast.Name) else ""
                fn_name = f"{owner}.{node.func.attr}" if owner else node.func.attr

            ln = node.lineno
            snippet = redact_secrets(lines[ln - 1].strip() if 0 < ln <= len(lines) else "")

            if fn_name in ("eval", "exec"):
                items.append(
                    AgentFindingItem(
                        agent="security_guardian",
                        type="security",
                        category="code_injection",
                        severity="high",
                        title=f"Dynamic code execution via `{fn_name}()`",
                        description=f"`{fn_name}()` executes arbitrary expressions or code and is dangerous if any input is user-controlled.",
                        file_path=file_path,
                        line_start=ln,
                        line_end=ln,
                        evidence=snippet,
                        recommendation="Replace with `ast.literal_eval()` for literals or explicit parsing/dispatch.",
                        scanner_source="python_ast_security",
                        rule_id="SEC_DANGEROUS_EVAL",
                        confidence=0.9,
                        verification_status="needs_review",
                    )
                )
            elif fn_name in ("pickle.loads", "pickle.load", "marshal.loads"):
                items.append(
                    AgentFindingItem(
                        agent="security_guardian",
                        type="security",
                        category="insecure_deserialization",
                        severity="high",
                        title=f"Unsafe deserialization call `{fn_name}`",
                        description="Deserializing untrusted payloads with `pickle` or `marshal` can trigger remote code execution.",
                        file_path=file_path,
                        line_start=ln,
                        line_end=ln,
                        evidence=snippet,
                        recommendation="Use JSON or a safe schema-validated serialization format.",
                        scanner_source="python_ast_security",
                        rule_id="SEC_INSECURE_DESERIALIZE",
                        confidence=0.9,
                        verification_status="needs_review",
                    )
                )
            elif fn_name.startswith("subprocess.") or fn_name == "os.system":
                shell_true = any(
                    kw.arg == "shell"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value is True
                    for kw in node.keywords
                )
                if shell_true or fn_name == "os.system":
                    items.append(
                        AgentFindingItem(
                            agent="security_guardian",
                            type="security",
                            category="command_injection",
                            severity="high",
                            title=f"Shell command execution via `{fn_name}`",
                            description="Invoking a system shell increases command-injection risk if arguments are constructed dynamically.",
                            file_path=file_path,
                            line_start=ln,
                            line_end=ln,
                            evidence=snippet,
                            recommendation="Use `subprocess.run([...], shell=False)` with an explicit argument list.",
                            scanner_source="python_ast_security",
                            rule_id="SEC_SHELL_EXEC",
                            confidence=0.9,
                            verification_status="needs_review",
                        )
                    )
    return items


async def run_security_guardian_agent(state: OrchestratorState) -> dict[str, Any]:
    """Correlate Bandit/Semgrep/detect-secrets findings, redact secrets, and review risky paths."""
    t0 = time.perf_counter()
    options = state.get("options") or {}
    if not options.get("security_analysis", True):
        summary = AgentExecutionSummary(
            agent_name="security_guardian",
            status="skipped",
            summary_text="Security analysis disabled in analysis options.",
        )
        return {"agent_summaries": [summary.model_dump()]}

    files = state.get("files", [])
    known_paths = {f["file_path"] for f in files}
    findings: list[AgentFindingItem] = []

    # 1. Consume deterministic security scanner results (Bandit, Semgrep, detect-secrets)
    for sig in state.get("static_signals", []):
        if sig.get("type") == "security":
            try:
                safe_sig = {
                    **sig,
                    "agent": "security_guardian",
                    "evidence": redact_secrets(str(sig.get("evidence") or "")),
                    "description": redact_secrets(str(sig.get("description") or "")),
                }
                findings.append(AgentFindingItem(**safe_sig))
            except (ValidationError, TypeError, ValueError) as exc:
                logger.debug("Skipping invalid security signal: %s", exc)
                continue

    # 2. Deterministic AST security pattern check
    for f in files:
        if f.get("language") == "python":
            findings.extend(_scan_python_security_ast(f["file_path"], f.get("content_text", "")))

    provider_mode = "deterministic_only"
    model_used = None
    warnings: list[str] = []

    code_files = [f for f in files if f.get("language") in ("python", "javascript", "typescript")]
    if code_files:
        llm = LLMProvider()
        context = wrap_untrusted_files(code_files, max_chars=14000)
        scanner_summary = [
            {
                "scanner": s.scanner_source,
                "rule_id": s.rule_id,
                "file_path": s.file_path,
                "line_start": s.line_start,
                "title": s.title,
            }
            for s in findings[:20]
        ]
        prompt = (
            f"Scanner findings (already redacted): {scanner_summary}\n\n"
            f"Review the repository snippets for additional unsafe input handling or security flaws. "
            f"NEVER output unredacted secret values.\n{context}"
        )
        llm_res = await llm.generate(
            system_prompt=SECURITY_GUARDIAN_SYSTEM,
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
                    try:
                        findings.append(
                            AgentFindingItem(
                                agent="security_guardian",
                                type="security",
                                category=str(raw.get("category") or "security_risk"),
                                severity=raw.get("severity") or "medium",
                                title=redact_secrets(str(raw.get("title") or "Security concern")),
                                description=redact_secrets(str(raw.get("description") or "")),
                                file_path=fp,
                                line_start=raw.get("line_start"),
                                line_end=raw.get("line_end"),
                                evidence=redact_secrets(str(raw.get("evidence") or "")),
                                recommendation=redact_secrets(str(raw.get("recommendation") or "")),
                                scanner_source="llm_security_guardian",
                                confidence=float(raw.get("confidence") or 0.65),
                                verification_status="needs_review",
                            )
                        )
                    except (ValidationError, TypeError, ValueError) as exc:
                        logger.debug("Skipping invalid LLM security finding: %s", exc)
                        continue
            else:
                warnings.append("Security Guardian LLM JSON invalid; retaining deterministic scanner findings.")

    duration_ms = int((time.perf_counter() - t0) * 1000)
    summary = AgentExecutionSummary(
        agent_name="security_guardian",
        status="completed_with_warnings" if warnings else "completed",
        provider_mode=provider_mode,
        model_used=model_used,
        duration_ms=duration_ms,
        summary_text=f"Evaluated {len(findings)} security alert(s) with secret redaction enforced.",
        metrics={"finding_count": len(findings)},
    )
    return {
        "findings": [item.model_dump() for item in findings],
        "agent_summaries": [summary.model_dump()],
        "warnings": warnings,
    }
