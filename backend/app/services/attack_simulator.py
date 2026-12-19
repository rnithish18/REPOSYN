"""Security Attack Simulator: runs ONLY against bundled vulnerable sample apps inside Docker."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from app.services.proof_mode import SANDBOX_CONSTRAINTS, SANDBOX_IMAGE, _is_docker_ready

ALLOWED_SIMULATION_TARGETS = ("sqli_demo", "xss_demo", "weak_auth_demo")

_BUNDLED_SIMULATOR_SCRIPT = r"""
import html
import json
import sqlite3

results = {}

# 1. SQL Injection sample (in-memory SQLite)
conn = sqlite3.connect(":memory:")
conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, role TEXT)")
conn.execute("INSERT INTO users (username, role) VALUES ('alice', 'user'), ('admin', 'superadmin')")
payload = "' OR '1'='1"
# Vulnerable query via string interpolation
vuln_rows = conn.execute(f"SELECT username, role FROM users WHERE username = '{payload}'").fetchall()
# Safe parameterized query
safe_rows = conn.execute("SELECT username, role FROM users WHERE username = ?", (payload,)).fetchall()
results["sqli_demo"] = {
    "reproduced": len(vuln_rows) == 2 and len(safe_rows) == 0,
    "evidence": f"Payload {payload!r} bypassed filter and returned {len(vuln_rows)} row(s): {vuln_rows}; parameterized query returned {len(safe_rows)} row(s).",
}

# 2. XSS sample (unescaped HTML template vs escaped output)
xss_payload = "<script>alert('xss')</script>"
vuln_html = f"<div class='comment'>{xss_payload}</div>"
safe_html = f"<div class='comment'>{html.escape(xss_payload)}</div>"
results["xss_demo"] = {
    "reproduced": "<script>" in vuln_html and "<script>" not in safe_html,
    "evidence": f"Unescaped output rendered raw tag: {vuln_html}; escaped output: {safe_html}",
}

# 3. Weak Authentication sample (plaintext comparison + hardcoded fallback token)
stored_passwords = {"admin": "admin123"}
def weak_login(user, pwd):
    return stored_passwords.get(user) == pwd or pwd == "dev-bypass"
results["weak_auth_demo"] = {
    "reproduced": weak_login("admin", "dev-bypass") is True,
    "evidence": "weak_login('admin', 'dev-bypass') succeeded via hardcoded bypass & plaintext credential table.",
}

print(json.dumps(results))
"""

_SCENARIO_CATALOG: dict[str, dict[str, str]] = {
    "sqli_demo": {
        "category": "SQL Injection",
        "risk_level": "critical",
        "title": "Unsanitized SQL string interpolation allows authentication/filter bypass",
        "recommended_fix": "Use parameterized SQL queries (`cursor.execute('... WHERE username = ?', (username,))`) or SQLAlchemy bound parameters.",
    },
    "xss_demo": {
        "category": "Cross-Site Scripting (XSS)",
        "risk_level": "high",
        "title": "Unescaped user input rendered into HTML template executes arbitrary script",
        "recommended_fix": "Escape untrusted values with `html.escape()` or framework auto-escaping and avoid `dangerouslySetInnerHTML`.",
    },
    "weak_auth_demo": {
        "category": "Weak Authentication",
        "risk_level": "critical",
        "title": "Plaintext credential comparison and hardcoded dev bypass allow unauthorized login",
        "recommended_fix": "Hash passwords with bcrypt/argon2, remove hardcoded bypass credentials, and enforce constant-time verification.",
    },
}


def run_security_attack_simulator(
    targets: list[str] | None = None,
    timeout_seconds: int = 60,
) -> dict[str, Any]:
    """Execute bundled SQLi/XSS/Weak-Auth simulations strictly inside --network=none Docker."""
    requested = targets or list(ALLOWED_SIMULATION_TARGETS)
    invalid = [t for t in requested if t not in ALLOWED_SIMULATION_TARGETS]
    if invalid:
        raise ValueError(
            f"Unsupported target(s): {', '.join(invalid)}. "
            f"Only bundled sample apps ({', '.join(ALLOWED_SIMULATION_TARGETS)}) are allowed."
        )

    docker_ok, docker_detail = _is_docker_ready()
    if not docker_ok:
        return {
            "status": "sandbox_unavailable",
            "container_isolated": False,
            "container_constraints": SANDBOX_CONSTRAINTS,
            "scenarios": [],
            "error": f"Docker sandbox unavailable: {docker_detail}",
        }

    with tempfile.TemporaryDirectory(prefix="reposyn_atk_") as tmpdir:
        ws = Path(tmpdir)
        (ws / "sim_runner.py").write_text(_BUNDLED_SIMULATOR_SCRIPT, encoding="utf-8")
        cmd = [
            "docker",
            "run",
            "--rm",
            *SANDBOX_CONSTRAINTS,
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-e",
            "HOME=/tmp",
            "-v",
            f"{ws.resolve()}:/workspace:ro",
            "-w",
            "/workspace",
            SANDBOX_IMAGE,
            "python",
            "sim_runner.py",
        ]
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
        except (OSError, subprocess.SubprocessError) as exc:
            return {
                "status": "execution_error",
                "container_isolated": False,
                "container_constraints": SANDBOX_CONSTRAINTS,
                "scenarios": [],
                "error": f"Sandbox execution failed ({type(exc).__name__}).",
            }

    if proc.returncode != 0:
        return {
            "status": "execution_error",
            "container_isolated": True,
            "container_constraints": SANDBOX_CONSTRAINTS,
            "scenarios": [],
            "error": (proc.stderr or proc.stdout or f"Exit code {proc.returncode}").strip(),
        }

    try:
        parsed = json.loads((proc.stdout or "").strip())
    except json.JSONDecodeError as exc:
        return {
            "status": "execution_error",
            "container_isolated": True,
            "container_constraints": SANDBOX_CONSTRAINTS,
            "scenarios": [],
            "error": f"Failed to parse simulator output: {exc}",
        }

    scenarios: list[dict[str, Any]] = []
    for key in requested:
        meta = _SCENARIO_CATALOG[key]
        res = parsed.get(key) or {}
        scenarios.append(
            {
                "id": key,
                "category": meta["category"],
                "risk_level": meta["risk_level"],
                "title": meta["title"],
                "reproduced": bool(res.get("reproduced", False)),
                "evidence": str(res.get("evidence") or ""),
                "recommended_fix": meta["recommended_fix"],
            }
        )

    return {
        "status": "completed",
        "container_isolated": True,
        "container_constraints": SANDBOX_CONSTRAINTS,
        "scenarios": scenarios,
        "error": None,
    }
