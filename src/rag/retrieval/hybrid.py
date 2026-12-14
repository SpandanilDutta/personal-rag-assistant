"""Hybrid retriever combining dense vector search + BM25 via Reciprocal Rank Fusion."""

from __future__ import annotations

from typing import Any

from rag.interfaces import KeywordIndex, Reranker
from rag.models import Chunk, RetrievedChunk
from rag.retrieval.reranker import apply_reranker
from rag.retrieval.vector import VectorRetriever


class HybridRetriever:
    """Combines dense VectorRetriever and KeywordIndex using RRF + optional Reranker."""

    def __init__(
        self,
        vector_retriever: VectorRetriever,
        keyword_index: KeywordIndex,
        *,
        top_k: int = 5,
        candidate_top_k: int = 20,
        rrf_k: int = 60,
        reranker: Reranker | None = None,
    ) -> None:
        self._vector = vector_retriever
        self._keyword = keyword_index
        self._top_k = top_k
        self._candidate_top_k = max(top_k, candidate_top_k)
        self._rrf_k = rrf_k
        self._reranker = reranker

    def embed_query(self, query: str) -> list[float]:
        """Compute the dense embedding vector once for cache + retrieval reuse."""
        return self._vector.embed_query(query)

    def retrieve_with_embedding(
        self,
        query_embedding: list[float],
        top_k: int | None = None,
        filters: dict[str, Any] | None = None,
        *,
        query_text: str = "",
    ) -> list[RetrievedChunk]:
        """Fetch candidates from vector + BM25, fuse with RRF, and optionally rerank."""
        final_k = top_k if top_k is not None else self._top_k
        fetch_k = max(final_k, self._candidate_top_k)

        vector_hits = self._vector.retrieve_with_embedding(
            query_embedding, top_k=fetch_k, filters=filters
        )
        bm25_hits = (
            self._keyword.query(query_text, top_k=fetch_k, filters=filters)
            if query_text.strip()
            else []
        )

        rrf_scores: dict[str, float] = {}
        chunk_map: dict[str, Chunk] = {}

        for rank, item in enumerate(vector_hits, start=1):
            key = f"{item.chunk.chat_id or ''}:{item.chunk.chunk_id}"
            chunk_map[key] = item.chunk
            rrf_scores[key] = rrf_scores.get(key, 0.0) + (1.0 / (self._rrf_k + rank))

        for rank, item in enumerate(bm25_hits, start=1):
            key = f"{item.chunk.chat_id or ''}:{item.chunk.chunk_id}"
            chunk_map[key] = item.chunk
            rrf_scores[key] = rrf_scores.get(key, 0.0) + (1.0 / (self._rrf_k + rank))

        if not chunk_map:
            return []

        active_sources = (1 if vector_hits else 0) + (1 if bm25_hits else 0)
        max_possible = max(1e-9, active_sources / (self._rrf_k + 1))

        fused = [
            RetrievedChunk(
                chunk=chunk_map[key],
                score=min(1.0, raw_rrf / max_possible),
            )
            for key, raw_rrf in rrf_scores.items()
        ]
        fused.sort(key=lambda r: r.score, reverse=True)

        candidates = fused[:fetch_k]
        return apply_reranker(
            query_text or "",
            candidates,
            self._reranker if query_text.strip() else None,
            final_k,
        )

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        filters: dict[str, Any] | None = None,
    ) -> list[RetrievedChunk]:
        """Embed query once and run hybrid retrieval + optional reranking."""
        query_embedding = self.embed_query(query)
        return self.retrieve_with_embedding(
            query_embedding,
            top_k=top_k,
            filters=filters,
            query_text=query,
        )
