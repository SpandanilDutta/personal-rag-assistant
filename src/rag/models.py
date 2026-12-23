"""Core domain data models for the RAG pipeline.

Imports only Python standard library modules so every layer can depend on
these contracts without pulling in third-party SDKs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class IntentType(str, Enum):
    """Classified intent for an incoming user query."""

    DOCUMENT_GROUNDED = "document_grounded"
    CODE_UNDERSTANDING = "code_understanding"
    TECHNICAL_KNOWLEDGE = "technical_knowledge"
    OUT_OF_SCOPE = "out_of_scope"


class AnswerDepth(str, Enum):
    """Desired response depth and structure inferred from the user's question."""

    QUICK = "quick"
    CONCEPTUAL = "conceptual"
    COMPARISON = "comparison"
    DEEP_ANALYSIS = "deep_analysis"
    IMPLEMENTATION = "implementation"
    DEBUGGING = "debugging"


@dataclass(frozen=True)
class RawDocument:
    """Normalized output produced by any document or code parser."""

    source_file: str
    doc_type: str
    pages: list[tuple[int | None, str]]


@dataclass(frozen=True)
class Chunk:
    """Self-contained text passage with citation and filtering metadata."""

    chunk_id: str
    text: str
    source_file: str
    page: int | None
    section_title: str
    doc_type: str
    date_added: str
    tags: tuple[str, ...] = ()
    chat_id: str | None = None


@dataclass(frozen=True)
class RetrievedChunk:
    """Search result pairing a chunk with its normalized similarity score."""

    chunk: Chunk
    score: float


@dataclass(frozen=True)
class TokenUsage:
    """Token consumption reported by an LLM provider."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass(frozen=True)
class WebSearchResult:
    """Single web search result returned by a WebSearchClient."""

    title: str
    url: str
    snippet: str


@dataclass(frozen=True)
class AnswerResult:
    """Final response returned by the RAG answer orchestrator."""

    answer: str
    citations: list[str]
    found: bool
    intent: IntentType = IntentType.DOCUMENT_GROUNDED
    invalid_citations: list[str] = field(default_factory=list)
    provider_used: str = ""
    cache_hit: bool = False
    citation_details: list[dict[str, Any]] = field(default_factory=list)
    usage: TokenUsage | None = None
    web_sources: list[WebSearchResult] = field(default_factory=list)
