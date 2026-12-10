"""Protocol interfaces (ports) for pluggable RAG components.

Imports only Python standard library modules and core models.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

from rag.models import Chunk, RawDocument, RetrievedChunk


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
