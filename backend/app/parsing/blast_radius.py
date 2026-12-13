"""Blast Radius: compute direct & transitive file/function dependents using NetworkX + AST."""

from __future__ import annotations

import ast
import re
from collections import deque
from typing import Any

import networkx as nx

from app.models import DependencyEdge, RepoFile


def _find_python_callers(
    file_path: str,
    source: str,
    target_symbol: str,
) -> list[dict[str, Any]]:
    """Find Python functions/classes in `source` that call or reference `target_symbol`."""
    try:
        tree = ast.parse(source, filename=file_path)
    except SyntaxError:
        return []

    short_name = target_symbol.split(".")[-1]
    callers: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for sub in ast.walk(node):
                if isinstance(sub, ast.Call):
                    callee_name = None
                    if isinstance(sub.func, ast.Name):
                        callee_name = sub.func.id
                    elif isinstance(sub.func, ast.Attribute):
                        callee_name = sub.func.attr
                    if callee_name == short_name:
                        key = (node.name, sub.lineno)
                        if key not in seen:
                            seen.add(key)
                            callers.append(
                                {
                                    "file_path": file_path,
                                    "caller_symbol": node.name,
                                    "line": sub.lineno,
                                    "relation": "calls",
                                }
                            )
        elif isinstance(node, ast.Module):
            continue
    return callers


def _find_js_callers(
    file_path: str,
    source: str,
    target_symbol: str,
    symbols_json: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Find JS/TS call sites referencing `target_symbol` and map them to enclosing functions."""
    short_name = target_symbol.split(".")[-1]
    if not short_name:
        return []
    pattern = re.compile(rf"\b{re.escape(short_name)}\s*\(")
    funcs = (symbols_json or {}).get("functions") or []
    callers: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()

    for idx, line in enumerate(source.splitlines(), start=1):
        if not pattern.search(line):
            continue
        enclosing = "<module>"
        for fn in funcs:
            start = int(fn.get("start_line") or 0)
            end = int(fn.get("end_line") or 0)
            if start <= idx <= end:
                enclosing = str(fn.get("name") or "<module>")
                break
        key = (enclosing, idx)
        if key not in seen:
            seen.add(key)
            callers.append(
                {
                    "file_path": file_path,
                    "caller_symbol": enclosing,
                    "line": idx,
                    "relation": "calls",
                }
            )
    return callers


def compute_blast_radius(
    *,
    repo_files: list[RepoFile],
    dependency_edges: list[DependencyEdge],
    target_file: str,
    symbol_name: str | None = None,
    max_depth: int = 3,
) -> dict[str, Any]:
    """Compute file-level and function-level blast radius for a target file/symbol."""
    reverse_graph: nx.DiGraph = nx.DiGraph()
    file_by_path = {rf.file_path: rf for rf in repo_files}

    for rf in repo_files:
        reverse_graph.add_node(rf.file_path)

    for edge in dependency_edges:
        if edge.relation == "external_package":
            continue
        # Edge is source_file -> target_file (source imports target).
        # Reverse edge is target_file -> source_file (source depends on target).
        if edge.source_file != edge.target_file:
            reverse_graph.add_edge(
                edge.target_file,
                edge.source_file,
                relation=edge.relation,
            )

    # BFS on reverse_graph starting from target_file
    hop_by_file: dict[str, int] = {target_file: 0}
    queue: deque[tuple[str, int]] = deque([(target_file, 0)])
    impacted_files: list[dict[str, Any]] = []
    graph_edges: list[dict[str, Any]] = []

    while queue:
        current, depth = queue.popleft()
        if depth >= max_depth:
            continue
        for dependent in sorted(reverse_graph.successors(current)):
            edge_data = reverse_graph.get_edge_data(current, dependent) or {}
            graph_edges.append(
                {
                    "source": current,
                    "target": dependent,
                    "relation": edge_data.get("relation", "imports"),
                    "hop": depth + 1,
                }
            )
            if dependent not in hop_by_file:
                hop_by_file[dependent] = depth + 1
                queue.append((dependent, depth + 1))
                rf = file_by_path.get(dependent)
                impacted_files.append(
                    {
                        "file_path": dependent,
                        "hop": depth + 1,
                        "language": rf.language if rf else "unknown",
                        "relation": edge_data.get("relation", "imports"),
                    }
                )

    # Symbol / function-level caller analysis across target file + impacted files (and all files if needed)
    clean_symbol = (symbol_name or "").strip() or None
    impacted_symbols: list[dict[str, Any]] = []
    if clean_symbol:
        candidate_paths = [target_file] + [item["file_path"] for item in impacted_files]
        for fp in candidate_paths:
            rf = file_by_path.get(fp)
            if rf is None or not rf.content_text:
                continue
            if rf.language == "python":
                found = _find_python_callers(fp, rf.content_text, clean_symbol)
            elif rf.language in ("javascript", "typescript"):
                found = _find_js_callers(fp, rf.content_text, clean_symbol, rf.symbols_json)
            else:
                found = []
            for item in found:
                # Skip self-definition line if same function calls recursively? Keep recursive or external
                if fp == target_file and item["caller_symbol"] == clean_symbol.split(".")[-1]:
                    continue
                impacted_symbols.append(item)

    # Build React Flow nodes
    target_rf = file_by_path.get(target_file)
    nodes: list[dict[str, Any]] = [
        {
            "id": target_file,
            "label": f"{target_file}" + (f"::{clean_symbol}" if clean_symbol else ""),
            "file_path": target_file,
            "symbol_name": clean_symbol,
            "language": target_rf.language if target_rf else "unknown",
            "hop": 0,
            "is_target": True,
            "caller_count": sum(1 for s in impacted_symbols if s["file_path"] == target_file),
        }
    ]
    for item in impacted_files:
        fp = item["file_path"]
        nodes.append(
            {
                "id": fp,
                "label": fp,
                "file_path": fp,
                "symbol_name": None,
                "language": item["language"],
                "hop": item["hop"],
                "is_target": False,
                "caller_count": sum(1 for s in impacted_symbols if s["file_path"] == fp),
            }
        )

    direct_count = sum(1 for f in impacted_files if f["hop"] == 1)
    transitive_count = sum(1 for f in impacted_files if f["hop"] > 1)
    total_impact = len(impacted_files) + len(impacted_symbols)
    if total_impact >= 10:
        risk_level = "high"
    elif total_impact >= 4:
        risk_level = "medium"
    else:
        risk_level = "low"

    return {
        "target_file": target_file,
        "symbol_name": clean_symbol,
        "max_depth": max_depth,
        "nodes": nodes,
        "edges": graph_edges,
        "impacted_files": impacted_files,
        "impacted_symbols": impacted_symbols,
        "metrics": {
            "direct_dependents": direct_count,
            "transitive_dependents": transitive_count,
            "caller_count": len(impacted_symbols),
            "risk_level": risk_level,
        },
    }
