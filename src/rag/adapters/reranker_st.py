"""Lazy-loaded sentence-transformers CrossEncoder Reranker adapter."""

from __future__ import annotations

from typing import Any

from rag.models import RetrievedChunk
from rag.retrieval.reranker import sigmoid


class CrossEncoderReranker:
    """Re-scores candidate chunks using a local CrossEncoder model."""

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-base",
        device: str = "cpu",
    ) -> None:
        self._model_name = model_name
        self._device = device
        self._model: Any | None = None

    def _get_model(self) -> Any:
        if self._model is None:
            from sentence_transformers import CrossEncoder  # type: ignore[import-untyped]

            self._model = CrossEncoder(self._model_name, device=self._device)
        return self._model

    def rerank(
        self,
        query: str,
        candidates: list[RetrievedChunk],
        top_n: int,
    ) -> list[RetrievedChunk]:
        if not candidates:
            return []
        model = self._get_model()
        pairs = [(query, item.chunk.text) for item in candidates]
        raw_scores = model.predict(pairs)

        rescored = [
            RetrievedChunk(chunk=item.chunk, score=sigmoid(float(raw)))
            for item, raw in zip(candidates, raw_scores, strict=True)
        ]
        rescored.sort(key=lambda r: r.score, reverse=True)
        return rescored[:top_n]
