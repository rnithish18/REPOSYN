"""Syntax validation for generated unit tests without executing untrusted code."""

from __future__ import annotations

import ast
from typing import Tuple

from app.parsing.javascript_parser import parse_javascript_source


def validate_generated_test_syntax(
    test_code: str, language: str = "python"
) -> Tuple[str, str | None]:
    """Validate generated test syntax using Python AST or Tree-sitter without code execution."""
    if not test_code or not test_code.strip():
        return "syntax_invalid", "Generated test code is empty."

    if language == "python":
        try:
            ast.parse(test_code)
            return "syntax_valid", None
        except SyntaxError as exc:
            return "syntax_invalid", f"Line {exc.lineno}: {exc.msg}"

    if language in ("javascript", "typescript"):
        parsed = parse_javascript_source(test_code, file_path="generated.test.js", language_label=language)
        warnings = parsed.get("warnings") or []
        if warnings:
            first = warnings[0]
            return "syntax_invalid", f"Line {first.get('line')}: {first.get('message')}"
        return "syntax_valid", None

    return "not_checked", None
