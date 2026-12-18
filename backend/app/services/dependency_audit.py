"""Dependency Vulnerability Scan: runs pip-audit and npm audit inside an isolated Docker sandbox."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

from app.core.redaction import redact_secrets
from app.models import RepoFile

DEP_AUDIT_IMAGE = "reposyn-dep-audit:latest"

DEP_SANDBOX_CONSTRAINTS = [
    "--cap-drop=ALL",
    "--security-opt=no-new-privileges:true",
    "--cpus=0.5",
    "--memory=384m",
    "--pids-limit=64",
    "--tmpfs",
    "/tmp:rw,nosuid,nodev,size=128m",
]

_REQ_RE = re.compile(r"(^|/)requirements[^/]*\.txt$", re.IGNORECASE)


def is_requirements_file(file_path: str) -> bool:
    return bool(_REQ_RE.search(file_path.replace("\\", "/")))


def is_package_lock_file(file_path: str) -> bool:
    norm = file_path.replace("\\", "/").lstrip("/")
    return norm == "package-lock.json" or norm.endswith("/package-lock.json")


def parse_pip_audit_json(raw_json: str, file_path: str) -> list[dict[str, Any]]:
    """Parse `pip-audit -f json` output into normalized security findings."""
    data = json.loads(raw_json)
    deps = data.get("dependencies") if isinstance(data, dict) else None
    if not isinstance(deps, list):
        raise TypeError("Unexpected pip-audit JSON format: missing 'dependencies' list.")

    findings: list[dict[str, Any]] = []
    for dep in deps:
        if not isinstance(dep, dict):
            continue
        pkg = str(dep.get("name") or "").strip()
        version = str(dep.get("version") or "unknown").strip()
        vulns = dep.get("vulns") or []
        if not pkg or not isinstance(vulns, list):
            continue
        for v in vulns:
            if not isinstance(v, dict):
                continue
            advisory_id = str(v.get("id") or "UNKNOWN-ADVISORY").strip()
            fix_versions = v.get("fix_versions") or []
            fixed_version = (
                ", ".join(str(fv) for fv in fix_versions)
                if isinstance(fix_versions, list) and fix_versions
                else "none published"
            )
            desc = str(v.get("description") or "").strip()
            summary = desc[:400] if desc else f"Known vulnerability {advisory_id} in {pkg}=={version}."
            findings.append(
                {
                    "package": pkg,
                    "version": version,
                    "advisory_id": advisory_id,
                    "fixed_version": fixed_version,
                    "severity": "high",
                    "file_path": file_path,
                    "scanner_source": "pip-audit",
                    "rule_id": advisory_id[:120],
                    "title": f"Vulnerable dependency: {pkg}=={version} ({advisory_id})"[:280],
                    "description": (
                        f"Package `{pkg}` version `{version}` is affected by `{advisory_id}`. "
                        f"Fixed version: `{fixed_version}`. {summary}"
                    ),
                    "evidence": (
                        f"package={pkg} version={version} advisory={advisory_id} "
                        f"fixed_version={fixed_version}"
                    ),
                    "recommendation": (
                        f"Upgrade `{pkg}` to `{fixed_version}`."
                        if fixed_version != "none published"
                        else f"Review advisory `{advisory_id}` for `{pkg}` and apply vendor mitigation."
                    ),
                }
            )
    return findings


def _extract_npm_fixed_version(fix_avail: Any) -> str:
    if isinstance(fix_avail, dict):
        name = fix_avail.get("name")
        ver = fix_avail.get("version")
        if name and ver:
            return f"{name}@{ver}"
        return "fix available"
    if fix_avail is True:
        return "fix available"
    return "none published"


def parse_npm_audit_json(raw_json: str, file_path: str) -> list[dict[str, Any]]:
    """Parse `npm audit --package-lock-only --json` output into normalized security findings."""
    data = json.loads(raw_json)
    if not isinstance(data, dict):
        raise TypeError("Unexpected npm audit JSON format.")
    if "error" in data and isinstance(data["error"], dict):
        err_summary = data["error"].get("summary") or data["error"].get("code") or "npm audit error"
        raise ValueError(str(err_summary))

    findings: list[dict[str, Any]] = []
    vulns = data.get("vulnerabilities")
    if isinstance(vulns, dict):
        for pkg, info in vulns.items():
            if not isinstance(info, dict):
                continue
            severity = str(info.get("severity") or "medium").lower()
            if severity not in ("critical", "high", "medium", "low", "info"):
                severity = "medium"
            version = str(info.get("range") or "unknown").strip()
            fixed_version = _extract_npm_fixed_version(info.get("fixAvailable"))
            via_list = info.get("via") or []
            advisory_entries = [v for v in via_list if isinstance(v, dict)]
            if not advisory_entries:
                # Transitive reference only
                via_names = ", ".join(str(v) for v in via_list if isinstance(v, str)) or pkg
                advisory_id = f"NPM-{pkg}"
                findings.append(
                    {
                        "package": pkg,
                        "version": version,
                        "advisory_id": advisory_id,
                        "fixed_version": fixed_version,
                        "severity": severity,
                        "file_path": file_path,
                        "scanner_source": "npm-audit",
                        "rule_id": advisory_id[:120],
                        "title": f"Vulnerable npm dependency: {pkg} ({version})"[:280],
                        "description": (
                            f"Package `{pkg}` (`{version}`) has a transitive vulnerability via `{via_names}`. "
                            f"Fixed version: `{fixed_version}`."
                        ),
                        "evidence": (
                            f"package={pkg} version={version} advisory={advisory_id} "
                            f"fixed_version={fixed_version}"
                        ),
                        "recommendation": (
                            f"Update `{pkg}` ({fixed_version})."
                            if fixed_version != "none published"
                            else f"Review transitive dependency `{via_names}`."
                        ),
                    }
                )
            else:
                for adv in advisory_entries:
                    advisory_id = str(adv.get("source") or adv.get("url") or f"NPM-{pkg}").strip()
                    if advisory_id.startswith("https://github.com/advisories/"):
                        advisory_id = advisory_id.rsplit("/", 1)[-1]
                    adv_title = str(adv.get("title") or f"Vulnerability in {pkg}").strip()
                    adv_range = str(adv.get("range") or version).strip()
                    adv_sev = str(adv.get("severity") or severity).lower()
                    if adv_sev not in ("critical", "high", "medium", "low", "info"):
                        adv_sev = severity
                    findings.append(
                        {
                            "package": pkg,
                            "version": adv_range,
                            "advisory_id": advisory_id,
                            "fixed_version": fixed_version,
                            "severity": adv_sev,
                            "file_path": file_path,
                            "scanner_source": "npm-audit",
                            "rule_id": advisory_id[:120],
                            "title": f"Vulnerable npm dependency: {pkg} ({advisory_id})"[:280],
                            "description": (
                                f"Package `{pkg}` range `{adv_range}`: {adv_title}. "
                                f"Advisory: `{advisory_id}`. Fixed version: `{fixed_version}`."
                            ),
                            "evidence": (
                                f"package={pkg} version={adv_range} advisory={advisory_id} "
                                f"fixed_version={fixed_version}"
                            ),
                            "recommendation": (
                                f"Upgrade `{pkg}` ({fixed_version})."
                                if fixed_version != "none published"
                                else f"Review advisory `{advisory_id}` for `{pkg}`."
                            ),
                        }
                    )
    return findings


def _check_docker_and_image() -> tuple[bool, str]:
    docker_bin = shutil.which("docker")
    if not docker_bin:
        return False, "Docker CLI is not installed on this host."
    try:
        v = subprocess.run(
            [docker_bin, "version", "--format", "{{.Server.Version}}"],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
            encoding="utf-8",
            errors="replace",
        )
        if v.returncode != 0:
            return False, "Docker daemon is not running or unreachable."
        img = subprocess.run(
            [docker_bin, "image", "inspect", DEP_AUDIT_IMAGE],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
            encoding="utf-8",
            errors="replace",
        )
        if img.returncode != 0:
            return (
                False,
                (
                    f"Docker image '{DEP_AUDIT_IMAGE}' is not built locally. "
                    "Run `docker build -t reposyn-dep-audit:latest -f infrastructure/dep-audit.Dockerfile infrastructure`."
                ),
            )
        return True, (v.stdout or "").strip() or "available"
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"Docker check failed ({type(exc).__name__})."


def _run_in_dep_sandbox(
    ws: Path,
    workdir_in_container: str,
    inner_cmd: list[str],
    timeout_seconds: int,
) -> subprocess.CompletedProcess[str]:
    cmd = [
        "docker",
        "run",
        "--rm",
        *DEP_SANDBOX_CONSTRAINTS,
        "-e",
        "HOME=/tmp",
        "-e",
        "PIP_CACHE_DIR=/tmp/pip-cache",
        "-e",
        "npm_config_cache=/tmp/npm-cache",
        "-v",
        f"{ws.resolve()}:/workspace:ro",
        "-w",
        workdir_in_container,
        DEP_AUDIT_IMAGE,
        *inner_cmd,
    ]
    clean_env = {"PATH": os.environ.get("PATH", ""), "SystemRoot": os.environ.get("SystemRoot", "")}
    return subprocess.run(
        cmd,
        check=False,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        env=clean_env,
        encoding="utf-8",
        errors="replace",
    )


def run_dependency_vulnerability_scan(
    repo_files: list[RepoFile] | list[dict[str, Any]],
    timeout_seconds: int = 90,
) -> dict[str, Any]:
    """Run pip-audit and npm audit in the Docker sandbox; never silently report 0 if a scan fails."""
    normalized_files: list[tuple[str, str]] = []
    for rf in repo_files:
        if isinstance(rf, dict):
            fp = str(rf.get("file_path") or "")
            txt = str(rf.get("content_text") or "")
        else:
            fp = str(rf.file_path or "")
            txt = str(rf.content_text or "")
        if fp:
            normalized_files.append((fp, txt))

    req_files = [(fp, txt) for fp, txt in normalized_files if is_requirements_file(fp)]
    lock_files = [(fp, txt) for fp, txt in normalized_files if is_package_lock_file(fp)]
    pkg_jsons = [
        (fp, txt)
        for fp, txt in normalized_files
        if fp.replace("\\", "/").lstrip("/").endswith("package.json")
    ]

    notices: list[str] = []
    findings: list[dict[str, Any]] = []

    if not req_files and not lock_files:
        msg = "No requirements*.txt or package-lock.json files found in repository."
        notices.append(msg)
        return {
            "pip_audit_status": "skipped",
            "npm_audit_status": "skipped",
            "container_isolated": False,
            "findings": [],
            "notices": notices,
        }

    docker_ok, docker_detail = _check_docker_and_image()
    if not docker_ok:
        notices.append(f"Dependency audit could not run in Docker sandbox: {docker_detail}")
        return {
            "pip_audit_status": "unavailable" if req_files else "skipped",
            "npm_audit_status": "unavailable" if lock_files else "skipped",
            "container_isolated": False,
            "findings": [],
            "notices": notices,
        }

    pip_status = "skipped" if not req_files else "completed"
    npm_status = "skipped" if not lock_files else "completed"

    with tempfile.TemporaryDirectory(prefix="reposyn_dep_") as tmpdir:
        ws = Path(tmpdir)
        for fp, txt in [*req_files, *lock_files, *pkg_jsons]:
            rel = PurePosixPath(fp.replace("\\", "/").lstrip("/"))
            if ".." in rel.parts:
                continue
            dest = (ws / Path(*rel.parts)).resolve()
            if not str(dest).startswith(str(ws.resolve())):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(txt, encoding="utf-8")

        for fp, _txt in req_files:
            rel_posix = fp.replace("\\", "/").lstrip("/")
            try:
                proc = _run_in_dep_sandbox(
                    ws,
                    "/workspace",
                    ["pip-audit", "-r", f"/workspace/{rel_posix}", "-f", "json"],
                    timeout_seconds,
                )
                raw_out = (proc.stdout or "").strip()
                if not raw_out:
                    pip_status = "error"
                    notices.append(
                        f"pip-audit could not complete on {rel_posix}: "
                        f"{redact_secrets((proc.stderr or 'empty output').strip()[:240])}"
                    )
                    continue
                parsed = parse_pip_audit_json(raw_out, rel_posix)
                findings.extend(parsed)
            except (OSError, subprocess.SubprocessError, json.JSONDecodeError, ValueError) as exc:
                pip_status = "error"
                notices.append(f"pip-audit failed on {rel_posix}: {type(exc).__name__}: {exc}")

        for fp, _txt in lock_files:
            rel_posix = fp.replace("\\", "/").lstrip("/")
            lock_dir = str(PurePosixPath(rel_posix).parent)
            container_wd = "/workspace" if lock_dir in ("", ".") else f"/workspace/{lock_dir}"
            try:
                proc = _run_in_dep_sandbox(
                    ws,
                    container_wd,
                    ["npm", "audit", "--package-lock-only", "--json"],
                    timeout_seconds,
                )
                raw_out = (proc.stdout or "").strip()
                if not raw_out:
                    npm_status = "error"
                    notices.append(
                        f"npm audit could not complete on {rel_posix}: "
                        f"{redact_secrets((proc.stderr or 'empty output').strip()[:240])}"
                    )
                    continue
                parsed = parse_npm_audit_json(raw_out, rel_posix)
                findings.extend(parsed)
            except (OSError, subprocess.SubprocessError, json.JSONDecodeError, ValueError) as exc:
                npm_status = "error"
                notices.append(f"npm audit failed on {rel_posix}: {type(exc).__name__}: {exc}")

    return {
        "pip_audit_status": pip_status,
        "npm_audit_status": npm_status,
        "container_isolated": True,
        "findings": findings,
        "notices": notices,
    }
