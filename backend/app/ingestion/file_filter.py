"""Safe file filtering, path traversal protection, and language detection."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Dict, Iterable, List, Optional, Tuple

from pathspec import PathSpec

IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
    "out",
    ".next",
    ".nuxt",
    "coverage",
    "htmlcov",
    "target",
    "vendor",
    ".idea",
    ".vscode",
    "chroma_data",
    "postgres_data",
}

SECRET_FILENAMES = {
    ".env",
    ".env.local",
    ".env.development",
    ".env.production",
    ".env.staging",
    ".env.test",
    ".npmrc",
    ".pypirc",
    ".netrc",
    "id_rsa",
    "id_dsa",
    "id_ed25519",
    "credentials.json",
    "service-account.json",
    "secrets.json",
    "secrets.yaml",
    "secrets.yml",
}

SECRET_EXTENSIONS = {".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".kdbx"}

BINARY_OR_LOCK_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".ico",
    ".bmp",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".bz2",
    ".7z",
    ".rar",
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".bin",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".eot",
    ".mp3",
    ".mp4",
    ".wav",
    ".avi",
    ".mov",
    ".pyc",
    ".pyo",
    ".pyd",
    ".class",
    ".jar",
    ".war",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".lock",
}

LOCK_FILENAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "pipfile.lock",
    "uv.lock",
}

EXTENSION_TO_LANGUAGE: Dict[str, str] = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".json": "json",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".toml": "toml",
    ".md": "markdown",
    ".txt": "text",
    ".sql": "sql",
    ".sh": "shell",
    ".html": "html",
    ".css": "css",
    ".ini": "ini",
    ".cfg": "ini",
}


def sanitize_repo_path(raw_path: str) -> str:
    """Validate a repository-relative path and block path traversal attempts."""
    if not raw_path or "\x00" in raw_path:
        raise ValueError("Invalid empty or null-byte file path.")
    normalized = raw_path.replace("\\", "/").strip()
    if normalized.startswith("/") or (len(normalized) >= 2 and normalized[1] == ":"):
        raise ValueError(f"Absolute paths are not allowed: {raw_path}")
    posix = PurePosixPath(normalized)
    parts = posix.parts
    if not parts or any(part in ("..", ".", "") for part in parts):
        raise ValueError(f"Unsafe path traversal segment detected: {raw_path}")
    return posix.as_posix()


def detect_language(file_path: str) -> str:
    """Detect source language from extension or special filename."""
    lower = file_path.lower()
    name = PurePosixPath(lower).name
    if name == "dockerfile":
        return "dockerfile"
    if name in (".gitignore", ".env.example"):
        return "text"
    suffix = PurePosixPath(lower).suffix
    return EXTENSION_TO_LANGUAGE.get(suffix, "unknown")


def is_secret_file(file_path: str) -> bool:
    """Identify sensitive files that must never be indexed or exposed."""
    lower = file_path.lower()
    name = PurePosixPath(lower).name
    if name == ".env.example":
        return False
    if name in SECRET_FILENAMES or name.startswith(".env."):
        return True
    suffix = PurePosixPath(lower).suffix
    if suffix in SECRET_EXTENSIONS:
        return True
    if "secret" in name and suffix in {".json", ".yaml", ".yml", ".env"}:
        return True
    return False


@dataclass
class FilterDecision:
    included: bool
    reason: str
    language: str = "unknown"


@dataclass
class FilterSummary:
    included_paths: List[str] = field(default_factory=list)
    skipped_counts: Dict[str, int] = field(default_factory=dict)
    total_selected_bytes: int = 0

    def record_skip(self, reason: str) -> None:
        self.skipped_counts[reason] = self.skipped_counts.get(reason, 0) + 1


def build_gitignore_spec(gitignore_contents: Iterable[str]) -> Optional[PathSpec]:
    """Compile .gitignore rules safely if present."""
    lines: List[str] = []
    for content in gitignore_contents:
        for line in content.splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                lines.append(stripped)
    if not lines:
        return None
    return PathSpec.from_lines("gitignore", lines)


def evaluate_file_inclusion(
    raw_path: str,
    size_bytes: int,
    *,
    max_file_size_bytes: int,
    gitignore_spec: Optional[PathSpec] = None,
) -> FilterDecision:
    """Determine whether a single repository file is safe and supported for ingestion."""
    try:
        clean_path = sanitize_repo_path(raw_path)
    except ValueError:
        return FilterDecision(included=False, reason="unsafe_path")

    parts = PurePosixPath(clean_path).parts
    if any(part in IGNORED_DIRS for part in parts[:-1]):
        return FilterDecision(included=False, reason="ignored_directory")

    if is_secret_file(clean_path):
        return FilterDecision(included=False, reason="secret_file")

    name = PurePosixPath(clean_path.lower()).name
    suffix = PurePosixPath(clean_path.lower()).suffix
    if name in LOCK_FILENAMES or suffix in BINARY_OR_LOCK_EXTENSIONS:
        return FilterDecision(included=False, reason="binary_or_lock_file")

    if gitignore_spec is not None and gitignore_spec.match_file(clean_path):
        return FilterDecision(included=False, reason="gitignore")

    language = detect_language(clean_path)
    if language == "unknown":
        return FilterDecision(included=False, reason="unsupported_extension")

    if size_bytes < 0 or size_bytes > max_file_size_bytes:
        return FilterDecision(included=False, reason="oversized_file", language=language)

    return FilterDecision(included=True, reason="included", language=language)


def filter_repository_tree(
    entries: List[Tuple[str, int]],
    *,
    max_files: int,
    max_file_size_bytes: int,
    max_total_bytes: int,
    gitignore_spec: Optional[PathSpec] = None,
) -> Tuple[List[Tuple[str, int, str]], FilterSummary]:
    """Filter a repository file list under deterministic safety and size limits."""
    summary = FilterSummary()
    selected: List[Tuple[str, int, str]] = []

    # Prioritize core Python/JS/TS source files equally before docs/configs when hitting file count cap
    core_code_langs = {"python", "javascript", "typescript"}
    ordered_entries = sorted(
        entries,
        key=lambda item: (0 if detect_language(item[0]) in core_code_langs else 1, item[0]),
    )

    for raw_path, size_bytes in ordered_entries:
        decision = evaluate_file_inclusion(
            raw_path,
            size_bytes,
            max_file_size_bytes=max_file_size_bytes,
            gitignore_spec=gitignore_spec,
        )
        if not decision.included:
            summary.record_skip(decision.reason)
            continue

        if len(selected) >= max_files:
            summary.record_skip("file_count_limit")
            continue

        if summary.total_selected_bytes + size_bytes > max_total_bytes:
            summary.record_skip("total_size_limit")
            continue

        clean_path = sanitize_repo_path(raw_path)
        selected.append((clean_path, size_bytes, decision.language))
        summary.included_paths.append(clean_path)
        summary.total_selected_bytes += size_bytes

    return selected, summary
