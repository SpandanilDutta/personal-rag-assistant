"""Core reranking utilities (logit sigmoid normalization and helper)."""

from __future__ import annotations

import math

from rag.interfaces import Reranker
from rag.models import RetrievedChunk


def sigmoid(logit: float) -> float:
    """Map an unbounded cross-encoder logit into [0.0, 1.0]."""
    clamped = max(-50.0, min(50.0, float(logit)))
    return 1.0 / (1.0 + math.exp(-clamped))


def apply_reranker(
    query: str,
    candidates: list[RetrievedChunk],
    reranker: Reranker | None,
    top_n: int,
) -> list[RetrievedChunk]:
    """Rerank candidates if a Reranker is configured, else slice top_n."""
    if not candidates:
        return []
    if reranker is None:
        return candidates[:top_n]
    return reranker.rerank(query, candidates, top_n)
