"""Dense vector retriever backed by Embedder and VectorStore interfaces."""

from __future__ import annotations

from typing import Any

from rag.interfaces import Embedder, VectorStore
from rag.models import RetrievedChunk


class VectorRetriever:
    """Embeds a user query and fetches top-K chunks from a VectorStore."""

    def __init__(
        self,
        embedder: Embedder,
        vector_store: VectorStore,
        top_k: int = 5,
    ) -> None:
        self._embedder = embedder
        self._vector_store = vector_store
        self._top_k = top_k

    def embed_query(self, query: str) -> list[float]:
        """Compute the dense embedding vector for a user query."""
        return self._embedder.embed_query(query)

    def retrieve_with_embedding(
        self,
        query_embedding: list[float],
        top_k: int | None = None,
        filters: dict[str, Any] | None = None,
        *,
        query_text: str = "",  # accepted for signature parity with HybridRetriever
    ) -> list[RetrievedChunk]:
        """Fetch top-K chunks using a pre-computed query embedding."""
        _ = query_text
        k = top_k if top_k is not None else self._top_k
        return self._vector_store.query(query_embedding, top_k=k, filters=filters)

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        filters: dict[str, Any] | None = None,
    ) -> list[RetrievedChunk]:
        """Return top-K chunks ordered by descending similarity score."""
        query_embedding = self.embed_query(query)
        return self.retrieve_with_embedding(
            query_embedding, top_k=top_k, filters=filters
        )
