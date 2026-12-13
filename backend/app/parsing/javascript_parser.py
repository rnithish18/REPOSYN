"""Tree-sitter JavaScript/JSX parser extracting functions, classes, imports, and syntax errors."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import tree_sitter
import tree_sitter_javascript

_BRANCH_NODE_TYPES = {
    "if_statement",
    "for_statement",
    "for_in_statement",
    "while_statement",
    "do_statement",
    "catch_clause",
    "ternary_expression",
    "switch_case",
}


@lru_cache(maxsize=1)
def _get_js_parser() -> tree_sitter.Parser:
    language = tree_sitter.Language(tree_sitter_javascript.language())
    return tree_sitter.Parser(language)


def _node_text(source_bytes: bytes, node: tree_sitter.Node | None) -> str:
    if node is None:
        return ""
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _strip_quotes(raw: str) -> str:
    return raw.strip().strip("'\"`")


def _extract_params(source_bytes: bytes, params_node: tree_sitter.Node | None) -> list[str]:
    if params_node is None:
        return []
    params: list[str] = []
    for child in params_node.named_children:
        text = _node_text(source_bytes, child).strip()
        if text:
            params.append(text)
    return params


def _estimate_js_complexity(source_bytes: bytes, root: tree_sitter.Node) -> int:
    score = 1
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in _BRANCH_NODE_TYPES:
            score += 1
        elif node.type == "binary_expression":
            op = _node_text(source_bytes, node.child_by_field_name("operator"))
            if op in ("&&", "||", "??"):
                score += 1
        stack.extend(node.children)
    return score


def _collect_syntax_warnings(root: tree_sitter.Node) -> list[dict[str, Any]]:
    warnings: list[dict[str, Any]] = []
    seen_lines: set[int] = set()
    stack = [root]
    while stack:
        node = stack.pop()
        if node.is_error or node.is_missing or node.type == "ERROR":
            line = node.start_point[0] + 1
            if line not in seen_lines:
                seen_lines.add(line)
                warnings.append(
                    {
                        "type": "syntax_error",
                        "line": line,
                        "column": node.start_point[1],
                        "message": "Missing syntax token" if node.is_missing else "JavaScript syntax error",
                    }
                )
        stack.extend(node.children)
    warnings.sort(key=lambda w: w["line"])
    return warnings


def _extract_require_source(
    source_bytes: bytes, call_node: tree_sitter.Node
) -> str | None:
    fn_node = call_node.child_by_field_name("function")
    if fn_node is None:
        return None
    fn_name = _node_text(source_bytes, fn_node).strip()
    if fn_name not in ("require", "import"):
        return None
    args_node = call_node.child_by_field_name("arguments")
    if args_node is None or not args_node.named_children:
        return None
    first_arg = args_node.named_children[0]
    if first_arg.type in ("string", "template_string"):
        return _strip_quotes(_node_text(source_bytes, first_arg))
    return None


def parse_javascript_source(
    source: str, file_path: str = "<unknown>", language_label: str = "javascript"
) -> dict[str, Any]:
    """Parse JavaScript/JSX source via Tree-sitter into structured symbol metadata."""
    lines = source.splitlines()
    result: dict[str, Any] = {
        "language": language_label,
        "file_path": file_path,
        "line_count": len(lines),
        "classes": [],
        "functions": [],
        "imports": [],
        "exports": [],
        "warnings": [],
    }

    if not source.strip():
        return result

    source_bytes = source.encode("utf-8", errors="replace")
    parser = _get_js_parser()
    tree = parser.parse(source_bytes)
    root = tree.root_node

    # tree-sitter-javascript does not support TypeScript type annotations/interfaces,
    # so only emit syntax-error warnings for actual JavaScript/JSX files.
    if root.has_error and language_label != "typescript":
        result["warnings"] = _collect_syntax_warnings(root)

    def _visit_fn_record(
        name: str, fn_node: tree_sitter.Node, container_node: tree_sitter.Node | None = None
    ) -> dict[str, Any]:
        span_node = container_node or fn_node
        header = _node_text(source_bytes, fn_node)[:32]
        return {
            "name": name,
            "args": _extract_params(source_bytes, fn_node.child_by_field_name("parameters")),
            "is_async": header.lstrip().startswith("async "),
            "line_start": span_node.start_point[0] + 1,
            "line_end": span_node.end_point[0] + 1,
            "complexity": _estimate_js_complexity(source_bytes, fn_node),
        }

    def _handle_class(class_node: tree_sitter.Node, outer_node: tree_sitter.Node | None = None) -> None:
        name_node = class_node.child_by_field_name("name")
        class_name = _node_text(source_bytes, name_node).strip() or "AnonymousClass"
        body_node = class_node.child_by_field_name("body")
        methods: list[dict[str, Any]] = []
        if body_node is not None:
            for member in body_node.named_children:
                if member.type == "method_definition":
                    m_name_node = member.child_by_field_name("name")
                    m_name = _node_text(source_bytes, m_name_node).strip() or "method"
                    methods.append(_visit_fn_record(m_name, member))
        span_node = outer_node or class_node
        result["classes"].append(
            {
                "name": class_name,
                "bases": [],
                "methods": methods,
                "line_start": span_node.start_point[0] + 1,
                "line_end": span_node.end_point[0] + 1,
            }
        )

    def _walk(node: tree_sitter.Node) -> None:
        if node.type == "import_statement":
            src_node = node.child_by_field_name("source")
            module_name = _strip_quotes(_node_text(source_bytes, src_node))
            if module_name:
                result["imports"].append(
                    {
                        "module": module_name,
                        "names": [],
                        "level": 1 if module_name.startswith(".") else 0,
                        "line": node.start_point[0] + 1,
                    }
                )
            return

        if node.type == "call_expression":
            req_mod = _extract_require_source(source_bytes, node)
            if req_mod:
                result["imports"].append(
                    {
                        "module": req_mod,
                        "names": [],
                        "level": 1 if req_mod.startswith(".") else 0,
                        "line": node.start_point[0] + 1,
                    }
                )

        if node.type == "function_declaration":
            name_node = node.child_by_field_name("name")
            fn_name = _node_text(source_bytes, name_node).strip() or "anonymous"
            result["functions"].append(_visit_fn_record(fn_name, node))
            return

        if node.type == "class_declaration":
            _handle_class(node)
            return

        if node.type == "variable_declarator":
            name_node = node.child_by_field_name("name")
            value_node = node.child_by_field_name("value")
            if name_node is not None and value_node is not None and value_node.type in (
                "arrow_function",
                "function_expression",
            ):
                fn_name = _node_text(source_bytes, name_node).strip()
                result["functions"].append(_visit_fn_record(fn_name, value_node, node))
                return

        if node.type == "export_statement":
            decl = node.child_by_field_name("declaration")
            if decl is not None:
                if decl.type == "function_declaration":
                    fn_name = _node_text(source_bytes, decl.child_by_field_name("name")).strip() or "default"
                    result["functions"].append(_visit_fn_record(fn_name, decl, node))
                    result["exports"].append(fn_name)
                    return
                if decl.type == "class_declaration":
                    _handle_class(decl, node)
                    c_name = _node_text(source_bytes, decl.child_by_field_name("name")).strip() or "default"
                    result["exports"].append(c_name)
                    return

        for child in node.named_children:
            _walk(child)

    _walk(root)
    result["imports"].sort(key=lambda item: (item["line"], item["module"]))
    return result
