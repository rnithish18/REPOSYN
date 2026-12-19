"""Test Generator Pro: coverage-gap detection, bug regression tests, and Docker sandbox execution."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.redaction import redact_secrets
from app.models import Finding, RepoFile, Repository, TestSuggestion
from app.services.proof_mode import (
    _is_docker_ready,
    build_hardened_docker_command,
    build_reproducing_test,
)
from app.services.test_validation import validate_generated_test_syntax


def detect_coverage_gaps(
    repo: Repository,
    db: Session,
    *,
    job_id: str | None = None,
) -> dict[str, Any]:
    """Identify indexed functions that do not yet have generated TestSuggestion records."""
    files = list(
        db.scalars(
            select(RepoFile)
            .where(RepoFile.repo_id == repo.id)
            .order_by(RepoFile.file_path.asc())
        ).all()
    )
    q = select(TestSuggestion).where(TestSuggestion.repo_id == repo.id)
    if job_id:
        q = q.where(TestSuggestion.job_id == job_id)
    existing_tests = list(db.scalars(q).all())
    covered_pairs = {(t.file_path, t.function_name) for t in existing_tests}

    total_functions = 0
    gaps: list[dict[str, Any]] = []
    for rf in files:
        if rf.language not in ("python", "javascript", "typescript"):
            continue
        symbols = rf.symbols_json or {}
        for fn in symbols.get("functions") or []:
            if not isinstance(fn, dict) or not fn.get("name"):
                continue
            fn_name = str(fn["name"])
            if fn_name.startswith("_"):
                continue
            total_functions += 1
            if (rf.file_path, fn_name) not in covered_pairs:
                gaps.append(
                    {
                        "file_path": rf.file_path,
                        "function_name": fn_name,
                        "language": rf.language,
                        "line_start": int(fn.get("line_start") or 1),
                        "complexity": int(fn.get("complexity") or 1),
                    }
                )

    gaps.sort(key=lambda g: (-g["complexity"], g["file_path"], g["line_start"]))
    covered_count = max(0, total_functions - len(gaps))
    return {
        "repository_id": repo.id,
        "total_functions": total_functions,
        "covered_functions": covered_count,
        "uncovered_count": len(gaps),
        "gaps": gaps[:50],
    }


def generate_regression_test_for_bug(
    finding: Finding,
    repo_file: RepoFile | None,
) -> dict[str, Any]:
    """Build and syntax-validate a regression test for a fixed or suspected bug finding."""
    repro_code, framework = build_reproducing_test(finding, repo_file)
    safe_title = re.sub(r"[^A-Za-z0-9_ ]+", "", finding.title or "bug").strip()
    header = (
        f"# Regression test for finding {finding.id}: {safe_title}\n"
        f"# Target: {finding.file_path}:{finding.line_start or 1}\n"
    )
    test_code = header + repro_code
    lang = "python" if finding.file_path.endswith(".py") else "javascript"
    val_status, val_err = validate_generated_test_syntax(test_code, lang)
    fn_match = re.search(r"def\s+(test_[A-Za-z0-9_]+)", test_code)
    fn_name = fn_match.group(1) if fn_match else "test_regression"
    return {
        "file_path": finding.file_path,
        "function_name": fn_name,
        "framework": framework,
        "language": lang,
        "test_code": test_code,
        "validation_status": val_status,
        "validation_error": val_err,
    }


def run_generated_test_in_sandbox(
    test: TestSuggestion,
    repo_files: list[RepoFile],
    timeout_seconds: int = 60,
) -> dict[str, Any]:
    """Execute a generated Python test inside the isolated --network=none Docker sandbox."""
    if test.language != "python" or test.framework != "pytest":
        return {
            "test_id": test.id,
            "status": "unsupported_language",
            "passed": False,
            "container_isolated": False,
            "exit_code": None,
            "output": f"Sandbox execution currently supports Python pytest tests (got {test.language}/{test.framework}).",
        }

    docker_ok, docker_detail = _is_docker_ready()
    if not docker_ok:
        return {
            "test_id": test.id,
            "status": "sandbox_unavailable",
            "passed": False,
            "container_isolated": False,
            "exit_code": None,
            "output": f"Docker sandbox unavailable: {docker_detail}",
        }

    with tempfile.TemporaryDirectory(prefix="reposyn_testrun_") as tmpdir:
        ws = Path(tmpdir)
        for rf in repo_files:
            if rf.content_text is None:
                continue
            rel = PurePosixPath(rf.file_path.replace("\\", "/").lstrip("/"))
            if ".." in rel.parts:
                continue
            dest = (ws / Path(*rel.parts)).resolve()
            if not str(dest).startswith(str(ws.resolve())):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(rf.content_text, encoding="utf-8")

        (ws / "test_generated.py").write_text(test.test_code, encoding="utf-8")
        cmd = build_hardened_docker_command(ws, "test_generated.py")
        clean_env = {"PATH": os.environ.get("PATH", ""), "SystemRoot": os.environ.get("SystemRoot", "")}
        try:
            proc = subprocess.run(
                cmd,
                check=False,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                env=clean_env,
                encoding="utf-8",
                errors="replace",
            )
        except subprocess.TimeoutExpired:
            return {
                "test_id": test.id,
                "status": "timeout",
                "passed": False,
                "container_isolated": True,
                "exit_code": None,
                "output": f"Test execution timed out after {timeout_seconds}s inside container.",
            }
        except (OSError, subprocess.SubprocessError) as exc:
            return {
                "test_id": test.id,
                "status": "execution_error",
                "passed": False,
                "container_isolated": False,
                "exit_code": None,
                "output": f"Docker execution failed ({type(exc).__name__}).",
            }

    combined = redact_secrets(((proc.stdout or "") + "\n" + (proc.stderr or "")).strip())
    passed = proc.returncode == 0
    return {
        "test_id": test.id,
        "status": "passed" if passed else "failed",
        "passed": passed,
        "container_isolated": True,
        "exit_code": proc.returncode,
        "output": combined,
    }
