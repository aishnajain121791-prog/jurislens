"""Configurable sentence-transformers embedding provider."""

from functools import lru_cache
from typing import TYPE_CHECKING, Protocol

import numpy as np

from app.core.config import Settings

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer


class Embedder(Protocol):
    """Protocol for text embedding providers."""

    model_name: str

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        """Encode a list of strings into L2-normalized float32 embeddings."""


class SentenceTransformerEmbedder:
    """Sentence-transformers wrapper with lazy model initialization."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model: SentenceTransformer | None = None

    def _get_model(self) -> "SentenceTransformer":
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        """Return float32 L2-normalized embedding matrix of shape (N, D)."""
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        model = self._get_model()
        vectors = model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)


@lru_cache(maxsize=4)
def _cached_embedder(model_name: str) -> SentenceTransformerEmbedder:
    return SentenceTransformerEmbedder(model_name)


def get_embedder(settings: Settings) -> Embedder:
    """Return configured sentence-transformers embedder instance."""
    return _cached_embedder(settings.embedding_model)
