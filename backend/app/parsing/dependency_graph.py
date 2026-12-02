"""Dependency resolution and NetworkX graph analysis for indexed repository files."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import networkx as nx


_JS_EXTENSIONS = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx")


def _resolve_python_import(
    source_file: str,
    module: str,
    level: int,
    file_set: Set[str],
) -> Tuple[Optional[str], str]:
    """Resolve a Python import statement to an internal repository file if present."""
    src_dir = PurePosixPath(source_file).parent

    if level > 0:
        base_dir = src_dir
        for _ in range(level - 1):
            base_dir = base_dir.parent
        rel_parts = [p for p in module.split(".") if p]
        candidate_base = base_dir.joinpath(*rel_parts) if rel_parts else base_dir
        for suffix in (".py", "/__init__.py"):
            cand = candidate_base.as_posix() + suffix
            if cand in file_set:
                return cand, "relative_import"
        return None, "relative_import"

    if not module:
        return None, "external_package"

    mod_path = module.replace(".", "/")
    # Check direct module path as well as nested package prefixes (e.g. backend/app/...)
    prefixes: List[str] = [""]
    src_parts = PurePosixPath(source_file).parts
    for i in range(1, len(src_parts)):
        prefixes.append("/".join(src_parts[:i]) + "/")

    for prefix in prefixes:
        for suffix in (".py", "/__init__.py"):
            cand = f"{prefix}{mod_path}{suffix}".lstrip("/")
            if cand in file_set:
                return cand, "internal_import"

    # Also match common top-level roots if any file ends with that module path
    for known in sorted(file_set):
        if known.endswith(f"/{mod_path}.py") or known.endswith(f"/{mod_path}/__init__.py"):
            return known, "internal_import"

    return None, "external_package"


def _resolve_js_import(
    source_file: str,
    module: str,
    file_set: Set[str],
) -> Tuple[Optional[str], str]:
    """Resolve an ES/CommonJS relative import to an internal repository file if present."""
    if not module.startswith("."):
        return None, "external_package"

    src_dir = PurePosixPath(source_file).parent
    raw_target = src_dir.joinpath(module)
    # Normalize '..' segments manually in POSIX path space
    norm_parts: List[str] = []
    for part in raw_target.parts:
        if part in ("", "."):
            continue
        if part == "..":
            if norm_parts:
                norm_parts.pop()
            else:
                return None, "relative_import"
        else:
            norm_parts.append(part)

    base = "/".join(norm_parts)
    if base in file_set:
        return base, "relative_import"
    for ext in _JS_EXTENSIONS:
        if f"{base}{ext}" in file_set:
            return f"{base}{ext}", "relative_import"
        if f"{base}/index{ext}" in file_set:
            return f"{base}/index{ext}", "relative_import"
    return None, "relative_import"


def build_dependency_graph(
    files_with_symbols: Sequence[Tuple[str, str, Optional[Dict[str, Any]]]]
) -> Dict[str, Any]:
    """Construct a NetworkX directed graph, detect cycles, and return edges & graph metrics."""
    file_set: Set[str] = {fp for fp, _lang, _sym in files_with_symbols}
    lang_by_file: Dict[str, str] = {fp: lang for fp, lang, _sym in files_with_symbols}

    graph = nx.DiGraph()
    for fp in sorted(file_set):
        graph.add_node(fp, language=lang_by_file[fp])

    raw_edges: List[Dict[str, Any]] = []
    seen_edges: Set[Tuple[str, str, str]] = set()
    external_packages: Dict[str, int] = {}

    for source_file, lang, symbols in files_with_symbols:
        if not symbols:
            continue
        for imp in symbols.get("imports", []):
            module = str(imp.get("module") or "").strip()
            level = int(imp.get("level") or 0)
            names = imp.get("names") or []
            symbol_label = ", ".join(names[:3]) if names else None

            if lang == "python":
                target_file, relation = _resolve_python_import(
                    source_file, module, level, file_set
                )
            elif lang in ("javascript", "typescript"):
                target_file, relation = _resolve_js_import(source_file, module, file_set)
            else:
                continue

            if target_file and target_file != source_file:
                edge_key = (source_file, target_file, relation)
                if edge_key not in seen_edges:
                    seen_edges.add(edge_key)
                    graph.add_edge(source_file, target_file, relation=relation)
                    raw_edges.append(
                        {
                            "source_file": source_file,
                            "target_file": target_file,
                            "relation": relation,
                            "symbol_imported": symbol_label,
                            "is_cycle": False,
                        }
                    )
            elif relation == "external_package" and module:
                pkg_name = module.split(".")[0] if lang == "python" else (
                    "/".join(module.split("/")[:2]) if module.startswith("@") else module.split("/")[0]
                )
                external_packages[pkg_name] = external_packages.get(pkg_name, 0) + 1
                ext_key = (source_file, f"pkg:{pkg_name}", "external_package")
                if ext_key not in seen_edges:
                    seen_edges.add(ext_key)
                    raw_edges.append(
                        {
                            "source_file": source_file,
                            "target_file": f"pkg:{pkg_name}",
                            "relation": "external_package",
                            "symbol_imported": symbol_label,
                            "is_cycle": False,
                        }
                    )

    # Detect cycles across internal module edges (bounded to avoid combinatorial blowup)
    cycles: List[List[str]] = []
    cycle_edges: Set[Tuple[str, str]] = set()
    try:
        for idx, cycle in enumerate(nx.simple_cycles(graph)):
            if idx >= 50:
                break
            cycles.append(cycle)
            for i in range(len(cycle)):
                u = cycle[i]
                v = cycle[(i + 1) % len(cycle)]
                cycle_edges.add((u, v))
    except Exception:
        pass

    for edge in raw_edges:
        if edge["relation"] != "external_package":
            if (edge["source_file"], edge["target_file"]) in cycle_edges:
                edge["is_cycle"] = True

    nodes = []
    for node_id in sorted(graph.nodes):
        nodes.append(
            {
                "id": node_id,
                "language": lang_by_file.get(node_id, "unknown"),
                "in_degree": int(graph.in_degree(node_id)),
                "out_degree": int(graph.out_degree(node_id)),
            }
        )

    hubs = sorted(nodes, key=lambda n: (n["in_degree"] + n["out_degree"]), reverse=True)[:5]

    return {
        "nodes": nodes,
        "edges": raw_edges,
        "cycles": cycles,
        "external_packages": [
            {"name": name, "import_count": count}
            for name, count in sorted(external_packages.items(), key=lambda x: (-x[1], x[0]))
        ],
        "metrics": {
            "internal_file_count": len(nodes),
            "internal_edge_count": graph.number_of_edges(),
            "external_package_count": len(external_packages),
            "cycle_count": len(cycles),
            "top_hubs": hubs,
        },
    }
