"""Proof Mode: confirm bug findings with reproducing tests ONLY inside an isolated Docker container."""

from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

from app.core.redaction import redact_secrets
from app.models import Finding, RepoFile
from app.services.test_validation import validate_generated_test_syntax

SANDBOX_IMAGE = "python:3.12-slim"
SANDBOX_CONSTRAINTS = [
    "--network=none",
    "--read-only",
    "--tmpfs",
    "/tmp:rw,nosuid,nodev,size=64m",
    "--cap-drop=ALL",
    "--security-opt=no-new-privileges:true",
    "--cpus=0.5",
    "--memory=256m",
    "--pids-limit=64",
    "--user=65534:65534",
]


def _safe_module_import_path(file_path: str) -> str:
    clean = file_path.replace("\\", "/").lstrip("/").removesuffix(".py")
    return clean.replace("/", ".")


def _find_enclosing_python_function(source: str, line_start: int | None) -> str | None:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    target_line = line_start or 1
    best_name: str | None = None
    best_span = 10**9
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = node.lineno
            end = getattr(node, "end_lineno", start) or start
            if start <= target_line <= end and (end - start) < best_span:
                best_span = end - start
                best_name = node.name
    return best_name


def build_reproducing_test(finding: Finding, repo_file: RepoFile | None) -> tuple[str, str]:
    """Build a deterministic reproducing pytest script for a bug finding."""
    file_path = finding.file_path
    source = (repo_file.content_text if repo_file else "") or ""
    fn_name = _find_enclosing_python_function(source, finding.line_start) or "target_fn"
    safe_fn = re.sub(r"[^A-Za-z0-9_]", "_", fn_name)
    mod_path = _safe_module_import_path(file_path)
    cat = (finding.category or "").lower()
    title_l = (finding.title or "").lower()

    if not file_path.endswith(".py"):
        code = (
            "def test_reproduce_non_python_finding():\n"
            f'    """Reproducer stub for {file_path}:{finding.line_start or 1}."""\n'
            f"    finding_category = {cat!r}\n"
            "    assert finding_category != ''\n"
        )
        return code, "pytest"

    if "mutable" in cat or "mutable" in title_l:
        code = (
            f"import importlib\n\n"
            f"def test_reproduce_mutable_default_{safe_fn}():\n"
            f"    mod = importlib.import_module({mod_path!r})\n"
            f"    fn = getattr(mod, {fn_name!r})\n"
            f"    defaults = fn.__defaults__ or ()\n"
            f"    assert not any(isinstance(d, (list, dict, set)) for d in defaults), (\n"
            f"        'Mutable default argument detected on {fn_name}'\n"
            f"    )\n"
        )
    elif "zero" in cat or "division" in title_l:
        code = (
            f"import importlib\n\n"
            f"def test_reproduce_zero_division_{safe_fn}():\n"
            f"    mod = importlib.import_module({mod_path!r})\n"
            f"    fn = getattr(mod, {fn_name!r})\n"
            f"    # Invoke with empty/zero boundary input to confirm ZeroDivisionError guard\n"
            f"    result = fn([])\n"
            f"    assert result is not None\n"
        )
    else:
        code = (
            f"import importlib\n\n"
            f"def test_reproduce_{safe_fn}_boundary():\n"
            f"    mod = importlib.import_module({mod_path!r})\n"
            f"    fn = getattr(mod, {fn_name!r})\n"
            f"    assert callable(fn)\n"
            f"    # Boundary None invocation check for {file_path}:{finding.line_start or 1}\n"
            f"    try:\n"
            f"        fn(None)\n"
            f"    except (ValueError, TypeError):\n"
            f"        pass\n"
        )
    return code, "pytest"


def build_hardened_docker_command(workspace_dir: Path, test_rel_path: str = "test_repro.py") -> list[str]:
    """Construct the hardened, network-disabled, secret-free Docker command."""
    module_name = Path(test_rel_path).stem
    runner = (
        f"import {module_name} as m; "
        "fns = [getattr(m, n) for n in dir(m) if n.startswith('test_')]; "
        "[fn() for fn in fns]; "
        "print(f'PASSED {len(fns)} test(s)')"
    )
    return [
        "docker",
        "run",
        "--rm",
        *SANDBOX_CONSTRAINTS,
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        "-e",
        "HOME=/tmp",
        "-v",
        f"{workspace_dir.resolve()}:/workspace:ro",
        "-w",
        "/workspace",
        SANDBOX_IMAGE,
        "python",
        "-c",
        runner,
    ]


def _is_docker_ready() -> tuple[bool, str]:
    docker_bin = shutil.which("docker")
    if not docker_bin:
        return False, "Docker CLI is not installed on this host."
    try:
        proc = subprocess.run(
            [docker_bin, "version", "--format", "{{.Server.Version}}"],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            return False, "Docker daemon is not running or unreachable."
        return True, (proc.stdout or "").strip() or "available"
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"Docker check failed ({type(exc).__name__})."


def run_proof_mode_for_finding(
    finding: Finding,
    repo_files: list[RepoFile],
    *,
    timeout_seconds: int = 45,
) -> dict[str, Any]:
    """Generate a reproducing test and run it ONLY inside an isolated Docker sandbox."""
    file_by_path = {rf.file_path: rf for rf in repo_files}
    target_rf = file_by_path.get(finding.file_path)
    test_code, framework = build_reproducing_test(finding, target_rf)
    syntax_status, syntax_err = validate_generated_test_syntax(test_code, "python")

    docker_ok, docker_detail = _is_docker_ready()
    if not docker_ok:
        return {
            "finding_id": finding.id,
            "status": "sandbox_unavailable",
            "confirmed_bug": False,
            "framework": framework,
            "test_code": test_code,
            "syntax_status": syntax_status,
            "syntax_error": syntax_err,
            "container_isolated": False,
            "container_constraints": SANDBOX_CONSTRAINTS,
            "exit_code": None,
            "output": (
                f"Proof Mode refused host execution (fail-closed): {docker_detail} "
                "Install and start Docker to run reproducing tests in a --network=none container."
            ),
        }

    with tempfile.TemporaryDirectory(prefix="reposyn_proof_") as tmp:
        ws = Path(tmp)
        for rf in repo_files:
            rel = PurePosixPath(rf.file_path.lstrip("/"))
            if ".." in rel.parts:
                continue
            dest = (ws / rel).resolve()
            if not str(dest).startswith(str(ws.resolve())):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(rf.content_text or "", encoding="utf-8")

        (ws / "test_repro.py").write_text(test_code, encoding="utf-8")
        cmd = build_hardened_docker_command(ws, "test_repro.py")
        # Clean environment: strip all host secrets before invoking Docker CLI
        clean_env: dict[str, str] = {}
        for safe_var in ("PATH", "SYSTEMROOT"):
            if safe_var in os.environ:
                clean_env[safe_var] = os.environ[safe_var]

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
            combined = redact_secrets(((proc.stdout or "") + "\n" + (proc.stderr or "")).strip())[:3000]
            if proc.returncode == 1:
                proof_status = "reproduced"
                confirmed = True
            elif proc.returncode == 0:
                proof_status = "not_reproduced"
                confirmed = False
            else:
                proof_status = "execution_error"
                confirmed = False

            return {
                "finding_id": finding.id,
                "status": proof_status,
                "confirmed_bug": confirmed,
                "framework": framework,
                "test_code": test_code,
                "syntax_status": syntax_status,
                "syntax_error": syntax_err,
                "container_isolated": True,
                "container_constraints": SANDBOX_CONSTRAINTS,
                "exit_code": proc.returncode,
                "output": combined,
            }
        except subprocess.TimeoutExpired:
            return {
                "finding_id": finding.id,
                "status": "execution_error",
                "confirmed_bug": False,
                "framework": framework,
                "test_code": test_code,
                "syntax_status": syntax_status,
                "syntax_error": syntax_err,
                "container_isolated": True,
                "container_constraints": SANDBOX_CONSTRAINTS,
                "exit_code": None,
                "output": f"Isolated container timed out after {timeout_seconds}s.",
            }
