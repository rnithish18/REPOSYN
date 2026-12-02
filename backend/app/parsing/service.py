"""Unified code parsing dispatcher and repository symbol summary builder."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.parsing.javascript_parser import parse_javascript_source
from app.parsing.python_parser import parse_python_source

_ENTRY_FILENAMES = {
    "main.py",
    "app.py",
    "wsgi.py",
    "asgi.py",
    "manage.py",
    "__main__.py",
    "cli.py",
    "server.py",
    "index.js",
    "server.js",
    "app.js",
    "main.js",
    "index.ts",
    "main.ts",
    "app.tsx",
}


def parse_source_file(file_path: str, language: str, source: str) -> Optional[Dict[str, Any]]:
    """Parse supported source code languages into structured AST/Tree-sitter metadata."""
    if language == "python":
        return parse_python_source(source, file_path=file_path)
    if language in ("javascript", "typescript"):
        return parse_javascript_source(source, file_path=file_path, language_label=language)
    return None


def summarize_repository_code(
    files_with_symbols: Sequence[Tuple[str, str, Optional[Dict[str, Any]]]]
) -> Dict[str, Any]:
    """Compute repository-wide structural intelligence from parsed files."""
    total_classes = 0
    total_functions = 0
    total_imports = 0
    parser_warnings: List[Dict[str, Any]] = []
    entry_points: List[str] = []
    complex_functions: List[Dict[str, Any]] = []

    for file_path, language, symbols in files_with_symbols:
        name = PurePosixPath(file_path).name
        if name in _ENTRY_FILENAMES or name.lower() in {"app.tsx", "main.tsx"}:
            entry_points.append(file_path)

        if not symbols:
            continue

        classes = symbols.get("classes", [])
        functions = symbols.get("functions", [])
        imports = symbols.get("imports", [])
        warnings = symbols.get("warnings", [])

        total_classes += len(classes)
        total_functions += len(functions)
        total_imports += len(imports)

        for cls in classes:
            for method in cls.get("methods", []):
                total_functions += 1
                if int(method.get("complexity", 1)) >= 6:
                    complex_functions.append(
                        {
                            "file_path": file_path,
                            "symbol": f"{cls['name']}.{method['name']}",
                            "complexity": method["complexity"],
                            "line_start": method["line_start"],
                            "line_end": method["line_end"],
                        }
                    )

        for fn in functions:
            if int(fn.get("complexity", 1)) >= 6:
                complex_functions.append(
                    {
                        "file_path": file_path,
                        "symbol": fn["name"],
                        "complexity": fn["complexity"],
                        "line_start": fn["line_start"],
                        "line_end": fn["line_end"],
                    }
                )

        for warn in warnings:
            parser_warnings.append(
                {
                    "file_path": file_path,
                    "language": language,
                    "line": warn.get("line"),
                    "message": warn.get("message"),
                }
            )

    complex_functions.sort(key=lambda item: -item["complexity"])

    return {
        "total_classes": total_classes,
        "total_functions": total_functions,
        "total_imports": total_imports,
        "entry_points": sorted(set(entry_points)),
        "parser_warnings": parser_warnings,
        "complex_functions": complex_functions[:15],
    }
