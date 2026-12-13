"""Embedding generation with Sentence Transformers and deterministic offline fallback."""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Sequence
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("embeddings")

_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")
_CAMEL_RE = re.compile(r"([a-z0-9])([A-Z])")
EMBEDDING_DIM = 384

_st_model = None
_st_attempted = False


def tokenize_code_terms(text: str) -> list[str]:
    """Split identifiers (snake_case and camelCase) and paths into normalized search terms."""
    tokens: list[str] = []
    for raw in _TOKEN_RE.findall(text):
        lower_full = raw.lower()
        tokens.append(lower_full)
        camel_split = _CAMEL_RE.sub(r"\1 \2", raw)
        for part in camel_split.replace("_", " ").split():
            p = part.lower()
            if len(p) >= 2 and p != lower_full:
                tokens.append(p)
    return tokens


def _deterministic_embed_one(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    vec = [0.0] * dim
    terms = tokenize_code_terms(text)
    if not terms:
        vec[0] = 1.0
        return vec

    for term in terms:
        digest = hashlib.blake2b(term.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        weight = 1.0 + min(len(term), 12) * 0.05
        vec[idx] += sign * weight

    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _has_cached_hf_model(model_name: str) -> bool:
    """Avoid importing heavy torch/transformers stacks if the local HF cache has no weights."""
    if Path(model_name).exists():
        return True
    hub_dir = Path.home() / ".cache" / "huggingface" / "hub"
    if not hub_dir.exists():
        return False
    slug = model_name.replace("/", "--")
    return any(slug in p.name for p in hub_dir.iterdir() if p.is_dir())


def _get_sentence_transformer():
    global _st_model, _st_attempted
    settings = get_settings()
    if settings.app_env == "test" or not settings.enable_sentence_transformers:
        return None
    if _st_attempted:
        return _st_model

    _st_attempted = True
    if not _has_cached_hf_model(settings.embedding_model):
        logger.info(
            "Local cache for embedding model=%s not found; using fast deterministic code embedder.",
            settings.embedding_model,
        )
        _st_model = None
        return None

    try:
        from sentence_transformers import SentenceTransformer

        _st_model = SentenceTransformer(settings.embedding_model, local_files_only=True)
        logger.info("Loaded local SentenceTransformer model=%s", settings.embedding_model)
    except (OSError, RuntimeError, ValueError, ImportError) as exc:
        logger.info(
            "SentenceTransformer local cache unavailable (%s); using deterministic code embedder.",
            type(exc).__name__,
        )
        _st_model = None
    return _st_model


def embed_texts(texts: Sequence[str]) -> list[list[float]]:
    """Generate unit-length embeddings for a batch of code chunks or queries."""
    if not texts:
        return []
    model = _get_sentence_transformer()
    if model is not None:
        try:
            vectors = model.encode(list(texts), normalize_embeddings=True)
            return [vec.tolist() for vec in vectors]
        except (RuntimeError, ValueError, TypeError) as exc:
            logger.warning("SentenceTransformer encode failed (%s); falling back.", type(exc).__name__)
    return [_deterministic_embed_one(t) for t in texts]
