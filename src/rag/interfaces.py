"""Protocol interfaces (ports) for pluggable RAG components.

Imports only Python standard library modules and core models.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

from rag.models import AnswerResult, Chunk, RawDocument, RetrievedChunk, WebSearchResult


class Parser(Protocol):
    """Extracts normalized text and page/section structure from a file."""

    def parse(self, path: Path) -> RawDocument: ...


class Embedder(Protocol):
    """Generates dense vector embeddings for document chunks and queries."""

    def embed_texts(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class VectorStore(Protocol):
    """Persistent vector index supporting upsert, source cleanup, and query."""

    def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None: ...

    def delete_by_source(self, source_file: str) -> None: ...

    def query(
        self,
        embedding: list[float],
        top_k: int,
        filters: dict[str, Any] | None = None,
    ) -> list[RetrievedChunk]: ...


class LLMClient(Protocol):
    """Stateless text-generation interface for any LLM provider."""

    def generate(self, system_prompt: str, user_prompt: str) -> str: ...


class SemanticCache(Protocol):
    """Semantic response cache keyed by query embedding and context isolation key."""

    def lookup(
        self,
        query_embedding: list[float],
        *,
        threshold: float,
        context_key: str,
    ) -> AnswerResult | None: ...

    def store(
        self,
        question: str,
        query_embedding: list[float],
        result: AnswerResult,
        *,
        context_key: str,
    ) -> None: ...

    def clear(self) -> None: ...


class FileStorage(Protocol):
    """Object storage interface for uploaded chat files (S3/MinIO/R2 or local disk)."""

    def put_bytes(
        self,
        chat_id: str,
        filename: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str: ...

    def get_bytes(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...

    def presign_get_url(self, key: str, expires_in: int = 900) -> str: ...


class KeywordIndex(Protocol):
    """Keyword/BM25 index supporting upsert, chat-scoped deletion, and query."""

    def upsert(self, chunks: list[Chunk]) -> None: ...

    def delete_by_source(
        self, source_file: str, chat_id: str | None = None
    ) -> None: ...

    def delete_by_chat(self, chat_id: str) -> None: ...

    def query(
        self,
        text: str,
        top_k: int,
        filters: dict[str, Any] | None = None,
    ) -> list[RetrievedChunk]: ...


class Reranker(Protocol):
    """Re-scores retrieved candidates against the query and returns top_n."""

    def rerank(
        self,
        query: str,
        candidates: list[RetrievedChunk],
        top_n: int,
    ) -> list[RetrievedChunk]: ...


class WebSearchClient(Protocol):
    """Free web-search provider returning normalized WebSearchResult items."""

    def search(self, query: str, max_results: int = 5) -> list[WebSearchResult]: ...
