"""Python AST parser extracting classes, functions, imports, complexity, and syntax warnings."""

from __future__ import annotations

import ast
from typing import Any

_BRANCH_NODES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.Try,
    ast.ExceptHandler,
    ast.With,
    ast.AsyncWith,
    ast.IfExp,
    ast.comprehension,
)


def _estimate_complexity(node: ast.AST) -> int:
    """Estimate cyclomatic-like complexity for a function or method AST subtree."""
    score = 1
    for child in ast.walk(node):
        if isinstance(child, _BRANCH_NODES):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += max(1, len(child.values) - 1)
    return score


def _safe_unparse(node: ast.AST | None) -> str | None:
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except (ValueError, TypeError, RecursionError):
        return None


def _extract_args(args: ast.arguments) -> list[str]:
    names: list[str] = []
    for a in getattr(args, "posonlyargs", []):
        names.append(a.arg)
    for a in args.args:
        names.append(a.arg)
    if args.vararg:
        names.append(f"*{args.vararg.arg}")
    for a in args.kwonlyargs:
        names.append(a.arg)
    if args.kwarg:
        names.append(f"**{args.kwarg.arg}")
    return names


def _extract_function(node: ast.FunctionDef | ast.AsyncFunctionDef) -> dict[str, Any]:
    return {
        "name": node.name,
        "args": _extract_args(node.args),
        "returns": _safe_unparse(node.returns),
        "decorators": [_safe_unparse(d) or "" for d in node.decorator_list],
        "is_async": isinstance(node, ast.AsyncFunctionDef),
        "docstring": ast.get_docstring(node),
        "line_start": node.lineno,
        "line_end": node.end_lineno or node.lineno,
        "complexity": _estimate_complexity(node),
    }


def parse_python_source(source: str, file_path: str = "<unknown>") -> dict[str, Any]:
    """Parse Python source code with stdlib AST and capture structured symbols or syntax errors."""
    lines = source.splitlines()
    result: dict[str, Any] = {
        "language": "python",
        "file_path": file_path,
        "line_count": len(lines),
        "module_docstring": None,
        "classes": [],
        "functions": [],
        "imports": [],
        "warnings": [],
    }

    if not source.strip():
        return result

    try:
        tree = ast.parse(source, filename=file_path)
    except SyntaxError as exc:
        result["warnings"].append(
            {
                "type": "syntax_error",
                "line": exc.lineno or 1,
                "column": exc.offset or 0,
                "message": exc.msg or "Python syntax error",
            }
        )
        return result

    result["module_docstring"] = ast.get_docstring(tree)

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = [
                _extract_function(item)
                for item in node.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            result["classes"].append(
                {
                    "name": node.name,
                    "bases": [_safe_unparse(b) or "" for b in node.bases],
                    "decorators": [_safe_unparse(d) or "" for d in node.decorator_list],
                    "docstring": ast.get_docstring(node),
                    "methods": methods,
                    "line_start": node.lineno,
                    "line_end": node.end_lineno or node.lineno,
                }
            )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result["functions"].append(_extract_function(node))

    # Collect all imports (including local/conditional imports inside functions)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                result["imports"].append(
                    {
                        "module": alias.name,
                        "names": [alias.asname or alias.name],
                        "level": 0,
                        "line": node.lineno,
                    }
                )
        elif isinstance(node, ast.ImportFrom):
            result["imports"].append(
                {
                    "module": node.module or "",
                    "names": [a.name for a in node.names],
                    "level": node.level or 0,
                    "line": node.lineno,
                }
            )

    result["imports"].sort(key=lambda item: (item["line"], item["module"]))
    return result
