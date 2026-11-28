"""Cross-encoder reranking with sigmoid confidence calibration."""

import math
from functools import lru_cache
from typing import TYPE_CHECKING, Protocol

from app.core.config import Settings

if TYPE_CHECKING:
    from sentence_transformers import CrossEncoder


class Reranker(Protocol):
    """Protocol for cross-encoder passage rerankers."""

    model_name: str

    def score_pairs(self, query: str, passages: list[str]) -> list[float]:
        """Return calibrated relevance scores in [0.0, 1.0] for each passage."""


def _sigmoid(logit: float) -> float:
    if logit >= 0:
        z = math.exp(-logit)
        return 1.0 / (1.0 + z)
    z = math.exp(logit)
    return z / (1.0 + z)


class CrossEncoderReranker:
    """Lazy-loading sentence-transformers CrossEncoder wrapper."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model: CrossEncoder | None = None

    def _get_model(self) -> "CrossEncoder":
        if self._model is None:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name)
        return self._model

    def score_pairs(self, query: str, passages: list[str]) -> list[float]:
        """Score (query, passage) pairs and map logits to [0, 1]."""
        if not passages:
            return []
        model = self._get_model()
        pairs = [(query, passage) for passage in passages]
        raw_scores = model.predict(pairs, show_progress_bar=False)
        return [_sigmoid(float(score)) for score in raw_scores]


@lru_cache(maxsize=2)
def _cached_reranker(model_name: str) -> CrossEncoderReranker:
    return CrossEncoderReranker(model_name)


def get_reranker(settings: Settings) -> Reranker:
    """Return configured cross-encoder reranker instance."""
    return _cached_reranker(settings.reranker_model)
