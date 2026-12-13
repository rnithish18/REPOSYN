"""Secret detection and redaction helpers for logs, LLM prompts, and reports."""

from __future__ import annotations

import re
from collections.abc import Iterable

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "private_key",
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
            re.MULTILINE,
        ),
    ),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("groq_key", re.compile(r"\bgsk_[A-Za-z0-9]{20,}\b")),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("openai_like_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    (
        "bearer_token",
        re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[A-Za-z0-9._\-]{12,}"),
    ),
    (
        "url_credentials",
        re.compile(r"(https?://)([^:/\s]+):([^@/\s]+)@"),
    ),
    (
        "assignment_secret",
        re.compile(
            r"""(?ix)
            \b((?:[A-Za-z0-9_]*_)?(?:
                password|passwd|pass|pwd|secret|secret_key|api_key|apikey|
                access_key|access_token|auth_token|private_key|client_secret|
                signing_key|encryption_key|database_url|token|credential|credentials
            ))\b
            (\s*[:=]\s*)
            (["'`])([^"'`\r\n]{6,})\3
            """
        ),
    ),
)


def redact_secrets(text: str, extra_secrets: Iterable[str] = ()) -> str:
    """Redact known secret patterns and explicit runtime secret values from text."""
    if not text:
        return text

    redacted = text
    for secret in extra_secrets:
        if secret and len(secret) >= 6:
            redacted = redacted.replace(secret, "[REDACTED]")

    for label, pattern in _SECRET_PATTERNS:
        if label == "bearer_token":
            redacted = pattern.sub(r"\1[REDACTED:bearer_token]", redacted)
        elif label == "url_credentials":
            redacted = pattern.sub(r"\1[REDACTED:user]:[REDACTED:password]@", redacted)
        elif label == "assignment_secret":
            redacted = pattern.sub(r"\1\2\3[REDACTED:secret]\3", redacted)
        else:
            redacted = pattern.sub(f"[REDACTED:{label}]", redacted)

    return redacted
