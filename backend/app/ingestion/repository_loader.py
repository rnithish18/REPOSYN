"""Repository ingestion workflow connecting GitHub trees, safe filtering, parsing, and dependency graphs."""

from __future__ import annotations

import asyncio
import hashlib
from typing import Any

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import decrypt_secret
from app.database.base import utc_now
from app.database.session import get_session_factory
from app.indexing.chunker import ChunkRecord, chunk_source_file
from app.indexing.vector_store import upsert_repository_chunks
from app.ingestion.file_filter import (
    build_gitignore_spec,
    filter_repository_tree,
)
from app.ingestion.github import GitHubClient, GitHubIntegrationError
from app.models import CodeChunk, DependencyEdge, RepoFile, Repository, User
from app.parsing.dependency_graph import build_dependency_graph
from app.parsing.service import parse_source_file, summarize_repository_code

logger = get_logger("repository_loader")


async def _fetch_blobs_bounded(
    client: GitHubClient,
    owner: str,
    name: str,
    selected: list[tuple[str, int, str]],
    sha_by_path: dict[str, str],
) -> list[tuple[str, str, str]]:
    """Fetch selected blob contents concurrently with bounded concurrency."""
    semaphore = asyncio.Semaphore(6)
    results: list[tuple[str, str, str]] = []

    async def _worker(path: str, language: str) -> tuple[str, str, str] | None:
        blob_sha = sha_by_path.get(path)
        if not blob_sha:
            return None
        async with semaphore:
            text = await client.fetch_blob_text(owner, name, blob_sha)
        if text is None:
            return None
        return path, language, text

    tasks = [_worker(path, lang) for path, _size, lang in selected]
    for item in await asyncio.gather(*tasks):
        if item is not None:
            results.append(item)
    return results


def persist_parsed_files_and_graph(
    db: Session,
    repo: Repository,
    files_payload: list[tuple[str, str, str]],
    *,
    commit_sha: str | None = None,
    skipped_counts: dict[str, int] | None = None,
    tree_truncated: bool = False,
) -> dict[str, Any]:
    """Persist repository files, AST/Tree-sitter symbols, and NetworkX dependency edges."""
    settings = get_settings()
    skipped_map = dict(skipped_counts or {})

    db.execute(delete(CodeChunk).where(CodeChunk.repo_id == repo.id))
    db.execute(delete(DependencyEdge).where(DependencyEdge.repo_id == repo.id))
    db.execute(delete(RepoFile).where(RepoFile.repo_id == repo.id))
    db.flush()

    total_bytes = 0
    language_counts: dict[str, int] = {}
    parsed_records: list[tuple[str, str, dict[str, Any] | None]] = []
    all_chunks: list[ChunkRecord] = []
    now = utc_now()

    for file_path, language, content_text in files_payload:
        encoded = content_text.encode("utf-8")
        size_bytes = len(encoded)
        if size_bytes > settings.max_file_size_bytes:
            skipped_map["oversized_file"] = skipped_map.get("oversized_file", 0) + 1
            continue

        total_bytes += size_bytes
        language_counts[language] = language_counts.get(language, 0) + 1
        content_hash = hashlib.sha256(encoded).hexdigest()
        line_count = len(content_text.splitlines()) or 1
        symbols = parse_source_file(file_path, language, content_text)
        parsed_records.append((file_path, language, symbols))

        repo_file = RepoFile(
            repo_id=repo.id,
            file_path=file_path,
            language=language,
            content_hash=content_hash,
            size_bytes=size_bytes,
            line_count=line_count,
            content_text=content_text,
            symbols_json=symbols,
            indexed_at=now,
        )
        db.add(repo_file)
        db.flush()

        file_chunks = chunk_source_file(
            repo_id=repo.id,
            branch=repo.branch,
            file_path=file_path,
            language=language,
            content=content_text,
            symbols=symbols,
        )
        for ch in file_chunks:
            all_chunks.append(ch)
            db.add(
                CodeChunk(
                    file_id=repo_file.id,
                    repo_id=repo.id,
                    chunk_text=ch.chunk_text,
                    embedding_id=ch.embedding_id,
                    symbol_name=ch.symbol_name,
                    symbol_type=ch.symbol_type,
                    language=ch.language,
                    line_start=ch.line_start,
                    line_end=ch.line_end,
                    content_hash=ch.content_hash,
                )
            )

    vector_count = upsert_repository_chunks(repo.id, all_chunks)

    graph_data = build_dependency_graph(parsed_records)
    for edge in graph_data["edges"]:
        db.add(
            DependencyEdge(
                repo_id=repo.id,
                source_file=edge["source_file"],
                target_file=edge["target_file"],
                relation=edge["relation"],
                symbol_imported=edge["symbol_imported"],
                is_cycle=edge["is_cycle"],
            )
        )

    code_summary = summarize_repository_code(parsed_records)
    skipped_total = sum(skipped_map.values())

    if commit_sha is not None:
        repo.commit_sha = commit_sha
    repo.file_count = sum(language_counts.values())
    repo.skipped_file_count = skipped_total
    repo.total_bytes = total_bytes
    repo.indexing_status = "indexed"
    repo.index_error = None
    repo.last_indexed_at = now

    existing_arch: dict[str, Any] = dict(repo.architecture_json or {})
    existing_arch["ingestion_summary"] = {
        "included_count": repo.file_count,
        "skipped_count": skipped_total,
        "skipped_breakdown": skipped_map,
        "language_breakdown": language_counts,
        "tree_truncated": tree_truncated,
        "total_bytes": total_bytes,
        "chunk_count": vector_count,
    }
    existing_arch["code_summary"] = code_summary
    existing_arch["dependency_summary"] = {
        **graph_data["metrics"],
        "cycles": graph_data["cycles"],
        "external_packages": graph_data["external_packages"],
    }
    repo.architecture_json = existing_arch
    db.commit()
    return existing_arch


async def index_repository_async(repo_id: str, encrypted_token: str | None = None) -> None:
    """Execute full repository tree fetch, filtering, parsing, and graph persistence."""
    settings = get_settings()
    SessionLocal = get_session_factory()
    db: Session = SessionLocal()
    try:
        repo = db.get(Repository, repo_id)
        if repo is None:
            return

        repo.indexing_status = "indexing"
        repo.index_error = None
        db.commit()

        token = decrypt_secret(encrypted_token) if encrypted_token else ""
        client = GitHubClient(token=token or None)

        commit_sha, entries, tree_truncated = await client.fetch_tree(
            repo.owner, repo.name, repo.branch
        )

        archive_files = await client.fetch_archive_files(
            repo.owner, repo.name, commit_sha or repo.branch
        )

        sha_by_path = {entry.path: entry.sha for entry in entries}
        gitignore_contents: list[str] = []
        if archive_files is not None:
            gi_text = archive_files.get(".gitignore")
            if gi_text:
                gitignore_contents.append(gi_text)
        elif ".gitignore" in sha_by_path:
            gi_text = await client.fetch_blob_text(
                repo.owner, repo.name, sha_by_path[".gitignore"]
            )
            if gi_text:
                gitignore_contents.append(gi_text)

        gitignore_spec = build_gitignore_spec(gitignore_contents)
        selected, summary = filter_repository_tree(
            [(e.path, e.size) for e in entries],
            max_files=settings.max_repo_files,
            max_file_size_bytes=settings.max_file_size_bytes,
            max_total_bytes=settings.max_total_repo_bytes,
            gitignore_spec=gitignore_spec,
        )

        if archive_files is not None:
            fetched_files = [
                (path, lang, archive_files[path])
                for path, _size, lang in selected
                if path in archive_files
            ]
        else:
            fetched_files = await _fetch_blobs_bounded(
                client, repo.owner, repo.name, selected, sha_by_path
            )

        persist_parsed_files_and_graph(
            db,
            repo,
            fetched_files,
            commit_sha=commit_sha,
            skipped_counts=summary.skipped_counts,
            tree_truncated=tree_truncated,
        )
        logger.info(
            "Indexed repo=%s branch=%s files=%d skipped=%d",
            repo.id,
            repo.branch,
            repo.file_count,
            repo.skipped_file_count,
        )
    except GitHubIntegrationError as exc:
        logger.warning("Indexing failed for repo=%s: %s", repo_id, exc.message)
        repo = db.get(Repository, repo_id)
        if repo is not None:
            repo.indexing_status = "failed"
            repo.index_error = exc.message
            db.commit()
    except Exception as exc:  # noqa: BLE001 - persist failed indexing status on unexpected error
        logger.error("Unexpected error indexing repo=%s: %s", repo_id, type(exc).__name__)
        repo = db.get(Repository, repo_id)
        if repo is not None:
            repo.indexing_status = "failed"
            repo.index_error = "We couldn't finish indexing this repository. Please try again."
            db.commit()
    finally:
        db.close()


def run_repository_indexing_sync(repo_id: str, user_id: str) -> None:
    """Entrypoint suitable for FastAPI BackgroundTasks."""
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        user = db.get(User, user_id)
        encrypted_token = user.encrypted_github_token if user else None
    asyncio.run(index_repository_async(repo_id, encrypted_token))
