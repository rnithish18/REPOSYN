"""Repository ingestion workflow connecting GitHub trees, safe filtering, and database persistence."""

from __future__ import annotations

import asyncio
import hashlib
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import decrypt_secret
from app.database.base import utc_now
from app.database.session import get_session_factory
from app.ingestion.file_filter import (
    build_gitignore_spec,
    filter_repository_tree,
)
from app.ingestion.github import GitHubClient, GitHubIntegrationError
from app.models import RepoFile, Repository, User

logger = get_logger("repository_loader")


async def _fetch_blobs_bounded(
    client: GitHubClient,
    owner: str,
    name: str,
    selected: List[Tuple[str, int, str]],
    sha_by_path: Dict[str, str],
) -> List[Tuple[str, str, str]]:
    """Fetch selected blob contents concurrently with bounded concurrency."""
    semaphore = asyncio.Semaphore(6)
    results: List[Tuple[str, str, str]] = []

    async def _worker(path: str, language: str) -> Optional[Tuple[str, str, str]]:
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


async def index_repository_async(repo_id: str, encrypted_token: Optional[str] = None) -> None:
    """Execute full repository tree fetch, filtering, and persistence in a fresh DB session."""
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

        sha_by_path = {entry.path: entry.sha for entry in entries}
        gitignore_contents: List[str] = []
        if ".gitignore" in sha_by_path:
            gi_text = await client.fetch_blob_text(repo.owner, repo.name, sha_by_path[".gitignore"])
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

        fetched_files = await _fetch_blobs_bounded(
            client, repo.owner, repo.name, selected, sha_by_path
        )

        # Replace stored files cleanly on re-index
        db.execute(delete(RepoFile).where(RepoFile.repo_id == repo.id))
        db.flush()

        total_bytes = 0
        language_counts: Dict[str, int] = {}
        now = utc_now()

        for file_path, language, content_text in fetched_files:
            encoded = content_text.encode("utf-8")
            size_bytes = len(encoded)
            if size_bytes > settings.max_file_size_bytes:
                summary.record_skip("oversized_file")
                continue

            total_bytes += size_bytes
            language_counts[language] = language_counts.get(language, 0) + 1
            content_hash = hashlib.sha256(encoded).hexdigest()
            line_count = len(content_text.splitlines()) or 1

            db.add(
                RepoFile(
                    repo_id=repo.id,
                    file_path=file_path,
                    language=language,
                    content_hash=content_hash,
                    size_bytes=size_bytes,
                    line_count=line_count,
                    content_text=content_text,
                    symbols_json=None,
                    indexed_at=now,
                )
            )

        skipped_total = sum(summary.skipped_counts.values())
        repo.commit_sha = commit_sha
        repo.file_count = sum(language_counts.values())
        repo.skipped_file_count = skipped_total
        repo.total_bytes = total_bytes
        repo.indexing_status = "indexed"
        repo.index_error = None
        repo.last_indexed_at = now
        existing_arch: Dict[str, Any] = dict(repo.architecture_json or {})
        existing_arch["ingestion_summary"] = {
            "included_count": repo.file_count,
            "skipped_count": skipped_total,
            "skipped_breakdown": summary.skipped_counts,
            "language_breakdown": language_counts,
            "tree_truncated": tree_truncated,
            "total_bytes": total_bytes,
        }
        repo.architecture_json = existing_arch
        db.commit()
        logger.info(
            "Indexed repo=%s branch=%s files=%d skipped=%d",
            repo.id,
            repo.branch,
            repo.file_count,
            skipped_total,
        )
    except GitHubIntegrationError as exc:
        logger.warning("Indexing failed for repo=%s: %s", repo_id, exc.message)
        repo = db.get(Repository, repo_id)
        if repo is not None:
            repo.indexing_status = "failed"
            repo.index_error = exc.message
            db.commit()
    except Exception as exc:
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
