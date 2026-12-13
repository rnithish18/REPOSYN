"""ChromaDB vector storage and hybrid semantic + lexical retrieval."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chromadb

from app.core.config import get_settings
from app.core.logging import get_logger
from app.indexing.chunker import ChunkRecord
from app.indexing.embeddings import embed_texts, tokenize_code_terms

logger = get_logger("vector_store")

COLLECTION_NAME = "reposyn_code_chunks"
_clients: dict[str, Any] = {}


def _get_collection():
    settings = get_settings()
    persist_dir = str(Path(settings.chroma_persist_dir).resolve())
    Path(persist_dir).mkdir(parents=True, exist_ok=True)
    client = _clients.get(persist_dir)
    if client is None:
        client = chromadb.PersistentClient(path=persist_dir)
        _clients[persist_dir] = client
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def delete_repository_vectors(repo_id: str) -> None:
    """Remove all indexed chunks for a repository from ChromaDB."""
    try:
        collection = _get_collection()
        collection.delete(where={"repo_id": repo_id})
    except (OSError, RuntimeError, ValueError) as exc:
        logger.warning("Failed deleting vectors for repo=%s: %s", repo_id, type(exc).__name__)


def upsert_repository_chunks(repo_id: str, chunks: Sequence[ChunkRecord]) -> int:
    """Replace and embed all code chunks for a repository into ChromaDB."""
    delete_repository_vectors(repo_id)
    if not chunks:
        return 0

    collection = _get_collection()
    documents = [
        f"File: {c.file_path}\nSymbol: {c.symbol_name} ({c.symbol_type})\nLines: {c.line_start}-{c.line_end}\n\n{c.chunk_text}"
        for c in chunks
    ]
    embeddings = embed_texts(documents)
    ids = [c.embedding_id for c in chunks]
    metadatas = [
        {
            "repo_id": repo_id,
            "branch": c.branch,
            "file_path": c.file_path,
            "language": c.language,
            "symbol": c.symbol_name,
            "symbol_type": c.symbol_type,
            "line_start": c.line_start,
            "line_end": c.line_end,
            "content_hash": c.content_hash,
        }
        for c in chunks
    ]

    batch_size = 100
    for start in range(0, len(ids), batch_size):
        end = start + batch_size
        collection.upsert(
            ids=ids[start:end],
            embeddings=embeddings[start:end],
            documents=documents[start:end],
            metadatas=metadatas[start:end],
        )
    return len(chunks)


@dataclass
class RetrievedChunk:
    file_path: str
    symbol: str
    symbol_type: str
    language: str
    line_start: int
    line_end: int
    content: str
    score: float


def query_repository_chunks(
    repo_id: str,
    query: str,
    *,
    top_k: int = 6,
    language: str | None = None,
) -> list[RetrievedChunk]:
    """Retrieve and hybrid-rerank relevant chunks for a natural-language repository query."""
    collection = _get_collection()
    where_filter: dict[str, Any] = {"repo_id": repo_id}
    if language:
        where_filter = {"$and": [{"repo_id": repo_id}, {"language": language}]}

    # Fetch up to max(top_k*3, 15) candidates, safely bounded by collection count
    try:
        existing = collection.get(where=where_filter, include=[])
        available = len(existing.get("ids") or [])
    except (OSError, RuntimeError, ValueError):
        available = 0

    if available == 0:
        return []

    n_results = min(available, max(top_k * 3, 12))
    q_embedding = embed_texts([query])[0]
    raw = collection.query(
        query_embeddings=[q_embedding],
        n_results=n_results,
        where=where_filter,
        include=["documents", "metadatas", "distances"],
    )

    docs = (raw.get("documents") or [[]])[0]
    metas = (raw.get("metadatas") or [[]])[0]
    dists = (raw.get("distances") or [[]])[0]

    query_terms = set(tokenize_code_terms(query))
    candidates: list[RetrievedChunk] = []

    for doc, meta, dist in zip(docs, metas, dists):
        if not meta:
            continue
        vec_sim = max(0.0, 1.0 - float(dist))
        haystack = f"{meta.get('file_path', '')} {meta.get('symbol', '')} {doc}"
        doc_terms = set(tokenize_code_terms(haystack))
        overlap = len(query_terms & doc_terms) / max(1, len(query_terms))
        combined_score = round(0.65 * vec_sim + 0.35 * overlap, 4)

        candidates.append(
            RetrievedChunk(
                file_path=str(meta.get("file_path", "")),
                symbol=str(meta.get("symbol", "module")),
                symbol_type=str(meta.get("symbol_type", "block")),
                language=str(meta.get("language", "unknown")),
                line_start=int(meta.get("line_start", 1)),
                line_end=int(meta.get("line_end", 1)),
                content=doc,
                score=combined_score,
            )
        )

    candidates.sort(key=lambda c: -c.score)
    return candidates[:top_k]
