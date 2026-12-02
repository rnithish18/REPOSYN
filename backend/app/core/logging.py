"""Secret-redacting structured application logging."""

from __future__ import annotations

import logging
import sys

from app.core.config import get_settings
from app.core.redaction import redact_secrets


class RedactingFilter(logging.Filter):
    """Automatically redact credentials and secret tokens from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        settings = get_settings()
        secrets = [
            s
            for s in (settings.secret_key, settings.groq_api_key, settings.github_token)
            if s and len(s) >= 8 and s != "replace_with_a_random_secret"
        ]
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg, secrets)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(arg, secrets) if isinstance(arg, str) else arg
                    for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v, secrets) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def configure_logging() -> None:
    """Configure root logger once with redacting filter."""
    root = logging.getLogger("reposyn")
    if root.handlers:
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S",
        )
    )
    handler.addFilter(RedactingFilter())
    root.addHandler(handler)
    root.setLevel(logging.INFO)


def get_logger(name: str) -> logging.Logger:
    configure_logging()
    return logging.getLogger(f"reposyn.{name}")
