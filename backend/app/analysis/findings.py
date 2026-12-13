"""Finding validation, secret redaction, and deduplication utilities."""

from __future__ import annotations

import logging
from typing import Any

from pydantic import ValidationError

from app.agents.state import AgentFindingItem
from app.core.redaction import redact_secrets

logger = logging.getLogger(__name__)

SEVERITY_RANK = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "info": 4,
}


def validate_and_deduplicate_findings(
    raw_findings: list[dict[str, Any]],
    *,
    known_paths: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Validate candidate findings with Pydantic, redact secrets, and deduplicate overlapping alerts."""
    deduped: dict[tuple[str, str, int | None, str], dict[str, Any]] = {}

    for raw in raw_findings:
        if not isinstance(raw, dict):
            continue
        fp = str(raw.get("file_path") or "").strip()
        if known_paths is not None and fp and fp not in known_paths:
            continue

        sanitized = {
            **raw,
            "title": redact_secrets(str(raw.get("title") or "Potential issue"))[:290],
            "description": redact_secrets(str(raw.get("description") or "")),
            "evidence": redact_secrets(str(raw.get("evidence") or "")),
            "recommendation": redact_secrets(str(raw.get("recommendation") or "")),
        }
        try:
            validated = AgentFindingItem(**sanitized)
        except (ValidationError, TypeError, ValueError) as exc:
            logger.debug("Skipping invalid finding item: %s", exc)
            continue

        item_dict = validated.model_dump()
        key = (
            item_dict["file_path"],
            item_dict["type"],
            item_dict["line_start"],
            (item_dict.get("rule_id") or item_dict["title"].lower()[:60]),
        )

        existing = deduped.get(key)
        if existing is None:
            deduped[key] = item_dict
        else:
            # Keep higher severity or higher confidence finding when scanners and LLM overlap
            if SEVERITY_RANK.get(item_dict["severity"], 9) < SEVERITY_RANK.get(existing["severity"], 9) or item_dict["confidence"] > existing["confidence"]:
                deduped[key] = item_dict

    ordered = sorted(
        deduped.values(),
        key=lambda f: (
            SEVERITY_RANK.get(f["severity"], 9),
            f["file_path"],
            f.get("line_start") or 999999,
        ),
    )
    return ordered
