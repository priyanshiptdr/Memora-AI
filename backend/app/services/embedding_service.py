"""Embedding generation and L2 normalization service using Gemini embeddings."""

import math
import time

from app.core.config import get_settings
from app.services import gemini_service

_EMBED_BATCH_SIZE = 100
_EMBED_BATCH_DELAY_SECONDS = 1.5


def normalize_vector(values: list[float]) -> list[float]:
    """L2-normalize an embedding vector (required for truncated Gemini dimensions)."""
    norm = math.sqrt(sum(v * v for v in values))
    if norm <= 1e-12:
        return values
    return [v / norm for v in values]


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed and L2-normalize a batch of document chunk texts."""
    if not texts:
        return []

    vectors: list[list[float]] = []
    for start in range(0, len(texts), _EMBED_BATCH_SIZE):
        if start > 0:
            time.sleep(_EMBED_BATCH_DELAY_SECONDS)
        batch = texts[start : start + _EMBED_BATCH_SIZE]
        raw_vectors = gemini_service.embed_texts(batch)
        vectors.extend(normalize_vector(vec) for vec in raw_vectors)
    return vectors


def embed_query(query: str) -> list[float]:
    """Embed and L2-normalize a single retrieval query."""
    cleaned = query.strip()
    if not cleaned:
        raise ValueError("Query text cannot be empty.")
    [vec] = embed_texts([cleaned])
    return vec


def current_embedding_model_name() -> str:
    """Return configured embedding model identifier."""
    return get_settings().GEMINI_EMBEDDING_MODEL
