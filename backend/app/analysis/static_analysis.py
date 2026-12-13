"""Isolated deterministic static analysis and security scanner execution (Ruff, Bandit, Semgrep, detect-secrets)."""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.redaction import redact_secrets
from app.ingestion.file_filter import sanitize_repo_path

logger = get_logger("static_analysis")


def _find_cli(name: str) -> str | None:
    py_dir = Path(sys.executable).resolve().parent
    for candidate in (py_dir / f"{name}.exe", py_dir / name):
        if candidate.exists():
            return str(candidate)
    return shutil.which(name)


def _materialize_temp_repo(root: Path, files: list[dict[str, Any]]) -> dict[str, str]:
    """Write sanitized repository files into an isolated temporary directory."""
    rel_map: dict[str, str] = {}
    for f in files:
        raw_path = str(f.get("file_path") or "")
        try:
            clean_rel = sanitize_repo_path(raw_path)
        except ValueError:
            continue
        dest = (root / clean_rel).resolve()
        if not str(dest).startswith(str(root.resolve())):
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        content = str(f.get("content_text") or "")
        dest.write_text(content, encoding="utf-8", errors="replace")
        rel_map[str(dest)] = clean_rel
    return rel_map


def _to_rel_path(raw_path: str, root: Path) -> str:
    try:
        resolved = Path(raw_path).resolve()
        rel = resolved.relative_to(root.resolve())
        return rel.as_posix()
    except ValueError:
        return raw_path.replace("\\", "/").lstrip("./")


def _run_subprocess(cmd: list[str], cwd: Path, timeout: int) -> tuple[int, str, str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        check=False,
        capture_output=True,
        text=True,
        timeout=timeout,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout, proc.stderr


@lru_cache(maxsize=16)
def _cached_tool_version(binary_path: str) -> str:
    try:
        proc = subprocess.run(
            [binary_path, "--version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
            encoding="utf-8",
            errors="replace",
        )
        first = (proc.stdout or proc.stderr or "").strip().splitlines()
        return first[0].strip() if first else "installed"
    except (OSError, subprocess.SubprocessError):
        return "installed"


def _run_ruff(temp_dir: Path, timeout: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    ruff_bin = _find_cli("ruff")
    if not ruff_bin:
        return [], {"available": False, "reason": "Ruff binary not installed"}

    signals: list[dict[str, Any]] = []
    try:
        ver_out = _cached_tool_version(ruff_bin)
        _rc, stdout, _stderr = _run_subprocess(
            [ruff_bin, "check", "--output-format", "json", "--no-fix", "."],
            temp_dir,
            timeout,
        )
        entries = json.loads(stdout) if stdout.strip() else []
        for item in entries:
            code = str(item.get("code") or "")
            file_rel = _to_rel_path(str(item.get("filename") or ""), temp_dir)
            loc = item.get("location") or {}
            end_loc = item.get("end_location") or {}
            line_start = int(loc.get("row") or 1)
            line_end = int(end_loc.get("row") or line_start)
            msg = str(item.get("message") or "Lint rule triggered")

            if code.startswith(("S",)):
                ftype = "security"
                sev = "medium"
                cat = "unsafe_pattern"
            elif code.startswith(("F", "B", "E7")):
                ftype = "bug"
                sev = "medium" if code.startswith(("F82", "B", "E72")) else "low"
                cat = "static_bug_risk"
            else:
                ftype = "code_review"
                sev = "low"
                cat = "lint_style"

            signals.append(
                {
                    "type": ftype,
                    "category": cat,
                    "severity": sev,
                    "title": f"Ruff {code}: {msg}"[:280],
                    "description": msg,
                    "file_path": file_rel,
                    "line_start": line_start,
                    "line_end": line_end,
                    "evidence": redact_secrets(msg),
                    "recommendation": (
                        (item.get("fix") or {}).get("message")
                        or f"Address Ruff rule {code} at `{file_rel}:{line_start}`."
                    ),
                    "scanner_source": "ruff",
                    "rule_id": code or None,
                    "confidence": 0.9,
                    "verification_status": "needs_review",
                }
            )
        return signals, {
            "available": True,
            "version": ver_out.strip(),
            "finding_count": len(signals),
        }
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError, ValueError) as exc:
        return [], {"available": True, "error": type(exc).__name__, "finding_count": 0}


def _run_bandit(temp_dir: Path, timeout: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    bandit_bin = _find_cli("bandit")
    if not bandit_bin:
        return [], {"available": False, "reason": "Bandit binary not installed"}

    signals: list[dict[str, Any]] = []
    try:
        ver_out = _cached_tool_version(bandit_bin)
        _rc, stdout, _stderr = _run_subprocess(
            [bandit_bin, "-r", ".", "-f", "json", "-q"],
            temp_dir,
            timeout,
        )
        data = json.loads(stdout) if stdout.strip() else {}
        for item in data.get("results", []):
            file_rel = _to_rel_path(str(item.get("filename") or ""), temp_dir)
            line_num = int(item.get("line_number") or 1)
            line_range = item.get("line_range") or [line_num]
            sev = str(item.get("issue_severity") or "MEDIUM").lower()
            if sev not in ("critical", "high", "medium", "low"):
                sev = "medium"
            conf_str = str(item.get("issue_confidence") or "MEDIUM").upper()
            conf = 0.9 if conf_str == "HIGH" else (0.7 if conf_str == "MEDIUM" else 0.45)
            test_id = str(item.get("test_id") or "")
            issue_text = str(item.get("issue_text") or "Bandit security warning")
            code_snippet = redact_secrets(str(item.get("code") or "").strip())

            signals.append(
                {
                    "type": "security",
                    "category": str(item.get("test_name") or "bandit_security").lower(),
                    "severity": sev,
                    "title": f"Bandit {test_id}: {issue_text}"[:280],
                    "description": issue_text,
                    "file_path": file_rel,
                    "line_start": line_num,
                    "line_end": int(max(line_range)) if line_range else line_num,
                    "evidence": code_snippet[:600],
                    "recommendation": f"Review Bandit rule {test_id} and replace with a safer implementation.",
                    "scanner_source": "bandit",
                    "rule_id": test_id or None,
                    "confidence": conf,
                    "verification_status": "needs_review",
                }
            )
        return signals, {
            "available": True,
            "version": ver_out.splitlines()[0].strip() if ver_out else "installed",
            "finding_count": len(signals),
        }
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError, ValueError) as exc:
        return [], {"available": True, "error": type(exc).__name__, "finding_count": 0}


def _run_detect_secrets(temp_dir: Path, timeout: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    ds_bin = _find_cli("detect-secrets")
    if not ds_bin:
        return [], {"available": False, "reason": "detect-secrets binary not installed"}

    signals: list[dict[str, Any]] = []
    try:
        ver_out = _cached_tool_version(ds_bin)
        _rc, stdout, _stderr = _run_subprocess([ds_bin, "scan", "."], temp_dir, timeout)
        data = json.loads(stdout) if stdout.strip() else {}
        results = data.get("results") or {}
        for raw_file, items in results.items():
            file_rel = _to_rel_path(str(raw_file), temp_dir)
            for item in items:
                line_num = int(item.get("line_number") or 1)
                secret_type = str(item.get("type") or "Potential Secret")
                signals.append(
                    {
                        "type": "security",
                        "category": "hardcoded_secret",
                        "severity": "high",
                        "title": f"Potential hardcoded secret ({secret_type})",
                        "description": (
                            f"`detect-secrets` flagged a {secret_type} pattern in `{file_rel}` at line {line_num}. "
                            "The raw secret value has been redacted."
                        ),
                        "file_path": file_rel,
                        "line_start": line_num,
                        "line_end": line_num,
                        "evidence": f"[REDACTED:{secret_type}] at line {line_num}",
                        "recommendation": "Move credentials to environment variables or a secret manager and rotate exposed values.",
                        "scanner_source": "detect-secrets",
                        "rule_id": secret_type,
                        "confidence": 0.85,
                        "verification_status": "needs_review",
                    }
                )
        return signals, {
            "available": True,
            "version": ver_out.strip() or "installed",
            "finding_count": len(signals),
        }
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError, ValueError) as exc:
        return [], {"available": True, "error": type(exc).__name__, "finding_count": 0}


def _run_semgrep(temp_dir: Path, timeout: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    semgrep_bin = _find_cli("semgrep")
    if not semgrep_bin:
        return [], {
            "available": False,
            "reason": "Semgrep CLI binary is not installed in this environment",
            "finding_count": 0,
        }

    signals: list[dict[str, Any]] = []
    try:
        _rc_ver, ver_out, _ = _run_subprocess([semgrep_bin, "--version"], temp_dir, 8)
        _rc, stdout, _stderr = _run_subprocess(
            [semgrep_bin, "--config", "auto", "--json", "--quiet", "--no-git-ignore", "."],
            temp_dir,
            timeout,
        )
        data = json.loads(stdout) if stdout.strip() else {}
        for item in data.get("results", []):
            file_rel = _to_rel_path(str(item.get("path") or ""), temp_dir)
            start_line = int((item.get("start") or {}).get("line") or 1)
            end_line = int((item.get("end") or {}).get("line") or start_line)
            extra = item.get("extra") or {}
            sev_raw = str(extra.get("severity") or "WARNING").upper()
            sev = "high" if sev_raw == "ERROR" else ("medium" if sev_raw == "WARNING" else "low")
            msg = str(extra.get("message") or item.get("check_id") or "Semgrep rule match")
            lines_code = redact_secrets(str(extra.get("lines") or ""))
            signals.append(
                {
                    "type": "security",
                    "category": "semgrep_pattern",
                    "severity": sev,
                    "title": f"Semgrep: {msg}"[:280],
                    "description": msg,
                    "file_path": file_rel,
                    "line_start": start_line,
                    "line_end": end_line,
                    "evidence": lines_code[:500],
                    "recommendation": "Review the flagged pattern and apply secure coding guidance.",
                    "scanner_source": "semgrep",
                    "rule_id": str(item.get("check_id") or "")[:120] or None,
                    "confidence": 0.8,
                    "verification_status": "needs_review",
                }
            )
        return signals, {
            "available": True,
            "version": ver_out.strip(),
            "finding_count": len(signals),
        }
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError, ValueError) as exc:
        return [], {"available": True, "error": type(exc).__name__, "finding_count": 0}


def run_static_scanners_sync(files: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run all configured deterministic scanners on an isolated temporary copy of repository files."""
    if not files:
        return [], {"status": "no_files"}

    settings = get_settings()
    timeout = settings.scanner_timeout_seconds
    has_python = any(f.get("language") == "python" for f in files)

    all_signals: list[dict[str, Any]] = []
    metadata: dict[str, Any] = {}

    with tempfile.TemporaryDirectory(prefix="reposyn_scan_") as tmp:
        temp_dir = Path(tmp)
        _materialize_temp_repo(temp_dir, files)

        with ThreadPoolExecutor(max_workers=4) as pool:
            f_ruff = pool.submit(_run_ruff, temp_dir, timeout) if has_python else None
            f_bandit = pool.submit(_run_bandit, temp_dir, timeout) if has_python else None
            f_ds = pool.submit(_run_detect_secrets, temp_dir, timeout)
            f_sg = pool.submit(_run_semgrep, temp_dir, timeout)

            if f_ruff is not None:
                ruff_sigs, ruff_meta = f_ruff.result()
                all_signals.extend(ruff_sigs)
                metadata["ruff"] = ruff_meta
            else:
                metadata["ruff"] = {"available": _find_cli("ruff") is not None, "skipped": "no_python_files"}

            if f_bandit is not None:
                bandit_sigs, bandit_meta = f_bandit.result()
                all_signals.extend(bandit_sigs)
                metadata["bandit"] = bandit_meta
            else:
                metadata["bandit"] = {"available": _find_cli("bandit") is not None, "skipped": "no_python_files"}

            ds_sigs, ds_meta = f_ds.result()
            all_signals.extend(ds_sigs)
            metadata["detect_secrets"] = ds_meta

            sg_sigs, sg_meta = f_sg.result()
            all_signals.extend(sg_sigs)
            metadata["semgrep"] = sg_meta

    return all_signals, metadata


async def run_static_scanners(files: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Async wrapper executing deterministic scanners off the event loop."""
    return await asyncio.to_thread(run_static_scanners_sync, files)
