"""Syntax-aware semantic code chunker with line ranges, hashes, and secret redaction."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.core.redaction import redact_secrets


@dataclass
class ChunkRecord:
    file_path: str
    branch: str
    language: str
    symbol_name: str
    symbol_type: str
    line_start: int
    line_end: int
    chunk_text: str
    content_hash: str
    embedding_id: str


def _slice_lines(lines: List[str], start_1based: int, end_1based: int) -> str:
    start_idx = max(0, start_1based - 1)
    end_idx = min(len(lines), end_1based)
    return "\n".join(lines[start_idx:end_idx])


def _make_chunk(
    *,
    repo_id: str,
    branch: str,
    file_path: str,
    language: str,
    symbol_name: str,
    symbol_type: str,
    line_start: int,
    line_end: int,
    raw_text: str,
    seq_index: int,
) -> Optional[ChunkRecord]:
    sanitized = redact_secrets(raw_text).strip()
    if not sanitized:
        return None
    content_hash = hashlib.sha256(sanitized.encode("utf-8")).hexdigest()
    embedding_id = f"{repo_id}:{file_path}:{line_start}-{line_end}:{seq_index}:{content_hash[:10]}"
    return ChunkRecord(
        file_path=file_path,
        branch=branch,
        language=language,
        symbol_name=symbol_name[:250] or "module",
        symbol_type=symbol_type,
        line_start=line_start,
        line_end=line_end,
        chunk_text=sanitized,
        content_hash=content_hash,
        embedding_id=embedding_id,
    )


def chunk_source_file(
    *,
    repo_id: str,
    branch: str,
    file_path: str,
    language: str,
    content: str,
    symbols: Optional[Dict[str, Any]] = None,
    window_lines: int = 60,
    overlap_lines: int = 10,
) -> List[ChunkRecord]:
    """Split a source file into semantic chunks using AST/Tree-sitter spans with line fallback."""
    lines = content.splitlines()
    if not lines:
        return []

    chunks: List[ChunkRecord] = []
    seq = 0

    if symbols and not symbols.get("warnings"):
        semantic_spans: List[tuple[str, str, int, int]] = []

        for cls in symbols.get("classes", []):
            c_start = int(cls.get("line_start", 1))
            c_end = int(cls.get("line_end", c_start))
            c_name = str(cls.get("name", "Class"))
            methods = cls.get("methods", [])
            if c_end - c_start > 90 and methods:
                for method in methods:
                    m_start = int(method.get("line_start", c_start))
                    m_end = int(method.get("line_end", m_start))
                    semantic_spans.append(
                        (f"{c_name}.{method.get('name', 'method')}", "method", m_start, m_end)
                    )
            else:
                semantic_spans.append((c_name, "class", c_start, c_end))

        for fn in symbols.get("functions", []):
            f_start = int(fn.get("line_start", 1))
            f_end = int(fn.get("line_end", f_start))
            semantic_spans.append((str(fn.get("name", "function")), "function", f_start, f_end))

        semantic_spans.sort(key=lambda item: (item[2], item[3]))

        if semantic_spans:
            first_start = semantic_spans[0][2]
            if first_start > 1:
                header_text = _slice_lines(lines, 1, first_start - 1)
                header_chunk = _make_chunk(
                    repo_id=repo_id,
                    branch=branch,
                    file_path=file_path,
                    language=language,
                    symbol_name="module_imports_and_globals",
                    symbol_type="module",
                    line_start=1,
                    line_end=first_start - 1,
                    raw_text=header_text,
                    seq_index=seq,
                )
                if header_chunk is not None:
                    chunks.append(header_chunk)
                    seq += 1

            for sym_name, sym_type, start_line, end_line in semantic_spans:
                # Split extra-long functions/classes safely
                if end_line - start_line + 1 <= 120:
                    rec = _make_chunk(
                        repo_id=repo_id,
                        branch=branch,
                        file_path=file_path,
                        language=language,
                        symbol_name=sym_name,
                        symbol_type=sym_type,
                        line_start=start_line,
                        line_end=end_line,
                        raw_text=_slice_lines(lines, start_line, end_line),
                        seq_index=seq,
                    )
                    if rec is not None:
                        chunks.append(rec)
                        seq += 1
                else:
                    cursor = start_line
                    while cursor <= end_line:
                        sub_end = min(end_line, cursor + window_lines - 1)
                        rec = _make_chunk(
                            repo_id=repo_id,
                            branch=branch,
                            file_path=file_path,
                            language=language,
                            symbol_name=sym_name,
                            symbol_type=sym_type,
                            line_start=cursor,
                            line_end=sub_end,
                            raw_text=_slice_lines(lines, cursor, sub_end),
                            seq_index=seq,
                        )
                        if rec is not None:
                            chunks.append(rec)
                            seq += 1
                        if sub_end >= end_line:
                            break
                        cursor = sub_end - overlap_lines + 1
            if chunks:
                return chunks

    # Fallback overlapping line windows for configs, docs, or unparsed files
    cursor = 1
    total_lines = len(lines)
    while cursor <= total_lines:
        end_line = min(total_lines, cursor + window_lines - 1)
        rec = _make_chunk(
            repo_id=repo_id,
            branch=branch,
            file_path=file_path,
            language=language,
            symbol_name=f"lines_{cursor}_{end_line}",
            symbol_type="block",
            line_start=cursor,
            line_end=end_line,
            raw_text=_slice_lines(lines, cursor, end_line),
            seq_index=seq,
        )
        if rec is not None:
            chunks.append(rec)
            seq += 1
        if end_line >= total_lines:
            break
        cursor = end_line - overlap_lines + 1

    return chunks
