"""Agent 4: Test Architect Agent."""

from __future__ import annotations

import logging
import time
from pathlib import PurePosixPath
from typing import Any

from pydantic import ValidationError

from app.agents.prompts import (
    TEST_ARCHITECT_SYSTEM,
    extract_json_object,
    wrap_untrusted_files,
)
from app.agents.state import (
    AgentExecutionSummary,
    AgentGeneratedTestItem,
    OrchestratorState,
)
from app.services.llm_provider import LLMProvider
from app.services.test_validation import validate_generated_test_syntax

logger = logging.getLogger(__name__)


def _module_import_path(file_path: str) -> str:
    clean = file_path.removesuffix(".py")
    return clean.replace("/", ".").strip(".")


def _build_deterministic_python_test(file_path: str, fn: dict[str, Any]) -> AgentGeneratedTestItem:
    fn_name = str(fn.get("name") or "target_fn")
    args = [a for a in (fn.get("args") or []) if a not in ("self", "cls")]
    mod_path = _module_import_path(file_path)
    arg_placeholders = ", ".join("None" for _ in args)
    is_async = bool(fn.get("is_async", False))

    if is_async:
        code = (
            f'"""Suggested unit test scaffold for {file_path}::{fn_name} (review before running)."""\n'
            "import pytest\n"
            f"# Adjust import path to match PYTHONPATH: from {mod_path} import {fn_name}\n\n\n"
            "@pytest.mark.asyncio\n"
            f"async def test_{fn_name}_happy_and_invalid_inputs() -> None:\n"
            f"    # Normal input case: replace sample arguments ({', '.join(args) or 'none'})\n"
            f"    # result = await {fn_name}({arg_placeholders})\n"
            "    assert True\n\n\n"
            "@pytest.mark.asyncio\n"
            f"async def test_{fn_name}_boundary_and_exception() -> None:\n"
            "    # Verify expected exception or boundary behavior on invalid input\n"
            "    with pytest.raises((ValueError, TypeError)):\n"
            '        raise ValueError("Replace with actual invalid call")\n'
        )
    else:
        code = (
            f'"""Suggested unit test scaffold for {file_path}::{fn_name} (review before running)."""\n'
            "import pytest\n"
            f"# Adjust import path to match PYTHONPATH: from {mod_path} import {fn_name}\n\n\n"
            f"def test_{fn_name}_normal_case() -> None:\n"
            f"    # Normal input case: supply realistic values for ({', '.join(args) or 'no args'})\n"
            f"    # result = {fn_name}({arg_placeholders})\n"
            "    assert True\n\n\n"
            f"def test_{fn_name}_invalid_and_boundary_case() -> None:\n"
            "    # Test None / empty / out-of-range boundaries and expected exceptions\n"
            "    with pytest.raises((ValueError, TypeError)):\n"
            '        raise ValueError("Replace with actual invalid call")\n'
        )

    status, err = validate_generated_test_syntax(code, "python")
    return AgentGeneratedTestItem(
        file_path=file_path,
        function_name=fn_name,
        framework="pytest",
        language="python",
        test_code=code,
        test_plan={
            "summary": f"Covers normal path, boundary conditions, and invalid inputs for `{fn_name}`.",
            "mocks_needed": ["Mock external network, filesystem, or DB calls if applicable."],
        },
        edge_cases=[
            "Normal expected input values",
            f"Empty or None values for parameters ({', '.join(args) or 'n/a'})",
            "Boundary extremes (0, negative, max length)",
            "Expected exception propagation on malformed inputs",
        ],
        validation_status=status,
        validation_error=err,
    )


def _build_deterministic_js_test(file_path: str, fn: dict[str, Any]) -> AgentGeneratedTestItem:
    fn_name = str(fn.get("name") or "targetFn")
    args = [a for a in (fn.get("args") or [])]
    stem = "./" + PurePosixPath(file_path).stem
    code = (
        f'// Suggested Vitest scaffold for {file_path}::{fn_name} (review before running)\n'
        'import { describe, it, expect } from "vitest";\n'
        f'// import {{ {fn_name} }} from "{stem}";\n\n'
        f'describe("{fn_name}", () => {{\n'
        '  it("handles valid input", () => {\n'
        f'    // const result = {fn_name}({", ".join("undefined" for _ in args)});\n'
        "    expect(true).toBe(true);\n"
        "  });\n\n"
        '  it("handles boundary and invalid inputs", () => {\n'
        f'    // Verify boundary behavior for ({", ".join(args) or "no params"})\n'
        "    expect(() => {\n"
        '      throw new Error("Replace with invalid input invocation");\n'
        "    }).toThrow();\n"
        "  });\n"
        "});\n"
    )
    status, err = validate_generated_test_syntax(code, "javascript")
    return AgentGeneratedTestItem(
        file_path=file_path,
        function_name=fn_name,
        framework="vitest",
        language="javascript",
        test_code=code,
        test_plan={
            "summary": f"Vitest suite covering valid, boundary, and error paths for `{fn_name}`.",
            "mocks_needed": ["Stub HTTP/DOM dependencies where needed."],
        },
        edge_cases=[
            "Valid nominal invocation",
            "null / undefined parameter handling",
            "Empty string or array boundary",
            "Thrown error path",
        ],
        validation_status=status,
        validation_error=err,
    )


def select_testable_targets(files: list[dict[str, Any]], max_targets: int = 6) -> list[tuple[str, str, dict[str, Any]]]:
    """Identify public non-test functions across indexed Python and JS/TS files."""
    targets: list[tuple[str, str, dict[str, Any]]] = []
    for f in files:
        fp = f["file_path"]
        lang = f.get("language", "")
        if lang not in ("python", "javascript", "typescript"):
            continue
        if "/tests/" in fp or fp.startswith("tests/") or ".test." in fp or ".spec." in fp:
            continue
        sym = f.get("symbols_json") or {}
        for fn in sym.get("functions", []):
            name = str(fn.get("name") or "")
            if name and not name.startswith("_"):
                targets.append((fp, lang, fn))
        for cls in sym.get("classes", []):
            for method in cls.get("methods", []):
                m_name = str(method.get("name") or "")
                if m_name and not m_name.startswith("_"):
                    targets.append((fp, lang, {**method, "name": f"{cls['name']}.{m_name}"}))

    targets.sort(key=lambda t: (-int(t[2].get("complexity", 1)), t[0], t[2]["name"]))
    return targets[:max_targets]


async def run_test_architect_agent(state: OrchestratorState) -> dict[str, Any]:
    """Generate syntax-validated unit test suggestions without running untrusted repo code."""
    t0 = time.perf_counter()
    options = state.get("options") or {}
    if not options.get("test_generation", True):
        summary = AgentExecutionSummary(
            agent_name="test_architect",
            status="skipped",
            summary_text="Test generation disabled in analysis options.",
        )
        return {"agent_summaries": [summary.model_dump()]}

    files = state.get("files", [])
    targets = select_testable_targets(files, max_targets=3)
    suggestions: list[AgentGeneratedTestItem] = []

    provider_mode = "deterministic_only"
    model_used = None
    warnings: list[str] = []

    if targets:
        llm = LLMProvider()
        target_files = [f for f in files if f["file_path"] in {t[0] for t in targets}]
        context = wrap_untrusted_files(target_files, max_chars=7500)
        prompt = (
            "Generate focused unit tests for these testable targets:\n"
            + "\n".join(
                f"- {fp} ({lang}): {fn['name']}({', '.join(fn.get('args', []))})"
                for fp, lang, fn in targets
            )
            + f"\n\n{context}"
        )
        llm_res = await llm.generate(
            system_prompt=TEST_ARCHITECT_SYSTEM,
            user_prompt=prompt,
            preferred_provider=state.get("preferred_provider", "auto"),
            preferred_model=state.get("preferred_model"),
            max_tokens=2200,
        )
        if llm_res.used_live_llm and llm_res.content:
            provider_mode = llm_res.provider_used
            model_used = llm_res.model_used
            parsed = extract_json_object(llm_res.content)
            if parsed and isinstance(parsed.get("tests"), list):
                for raw in parsed["tests"]:
                    if not isinstance(raw, dict):
                        continue
                    try:
                        lang = str(raw.get("language") or "python")
                        code = str(raw.get("test_code") or "")
                        v_status, v_err = validate_generated_test_syntax(code, lang)
                        suggestions.append(
                            AgentGeneratedTestItem(
                                file_path=str(raw.get("file_path") or targets[0][0]),
                                function_name=str(raw.get("function_name") or "generated_test"),
                                framework=raw.get("framework") or ("pytest" if lang == "python" else "vitest"),
                                language=lang if lang in ("python", "javascript", "typescript") else "python",
                                test_code=code,
                                test_plan=raw.get("test_plan") or {},
                                edge_cases=[str(x) for x in (raw.get("edge_cases") or [])],
                                validation_status=v_status,
                                validation_error=v_err,
                            )
                        )
                    except (ValidationError, TypeError, ValueError) as exc:
                        logger.debug("Skipping invalid LLM test suggestion: %s", exc)
                        continue
            else:
                warnings.append("Test Architect LLM output was not valid JSON; using deterministic scaffolds.")

    if not suggestions and targets:
        for fp, lang, fn in targets:
            if lang == "python":
                suggestions.append(_build_deterministic_python_test(fp, fn))
            else:
                suggestions.append(_build_deterministic_js_test(fp, fn))

    duration_ms = int((time.perf_counter() - t0) * 1000)
    summary = AgentExecutionSummary(
        agent_name="test_architect",
        status="completed_with_warnings" if warnings else "completed",
        provider_mode=provider_mode,
        model_used=model_used,
        duration_ms=duration_ms,
        summary_text=f"Generated {len(suggestions)} syntax-checked unit test suggestion(s).",
        metrics={
            "test_count": len(suggestions),
            "syntax_valid_count": sum(1 for s in suggestions if s.validation_status == "syntax_valid"),
        },
    )
    return {
        "test_suggestions": [item.model_dump() for item in suggestions],
        "agent_summaries": [summary.model_dump()],
        "warnings": warnings,
    }
