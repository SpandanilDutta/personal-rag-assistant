"""Offline tests for optional free Web Search integration and citation safety."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rag.config import (
    EmbeddingSettings,
    IngestSettings,
    LLMSettings,
    RetrievalSettings,
    SemanticCacheSettings,
    Settings,
    VectorStoreSettings,
    WebSearchSettings,
)
from rag.generation.answer import answer_question
from rag.generation.prompt import build_prompts
from rag.generation.router import classify_intent
from rag.models import AnswerResult, Chunk, IntentType, RetrievedChunk, WebSearchResult


class _FakeRetriever:
    def __init__(self, retrieved: list[RetrievedChunk] | None = None) -> None:
        self._retrieved = retrieved or []

    def embed_query(self, question: str) -> list[float]:
        return [1.0, 0.0]

    def retrieve_with_embedding(
        self,
        embedding: list[float],
        top_k: int = 5,
        filters: dict[str, Any] | None = None,
        query_text: str | None = None,
    ) -> list[RetrievedChunk]:
        return self._retrieved[:top_k]


class _FakeCache:
    def __init__(self, cached_result: AnswerResult) -> None:
        self.lookup_called = False
        self.store_called = False
        self._cached = cached_result

    def lookup(
        self, embedding: list[float], threshold: float, context_key: str = ""
    ) -> AnswerResult | None:
        self.lookup_called = True
        return self._cached

    def store(
        self,
        question: str,
        embedding: list[float],
        result: AnswerResult,
        context_key: str = "",
    ) -> None:
        self.store_called = True


class _FakeWebClient:
    def __init__(self, results: list[WebSearchResult]) -> None:
        self.queries: list[str] = []
        self._results = results

    def search(self, query: str, max_results: int = 5) -> list[WebSearchResult]:
        self.queries.append(query)
        return self._results[:max_results]


class _CaptureLLM:
    def __init__(self, reply: str) -> None:
        self.last_system = ""
        self.last_user = ""
        self._reply = reply

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        self.last_system = system_prompt
        self.last_user = user_prompt
        return self._reply


def _settings(cache_enabled: bool = True) -> Settings:
    return Settings(
        llm=LLMSettings(
            provider="gemini",
            gemini_model="gemini-2.5-flash",
            groq_model="llama-3.1-8b-instant",
            ollama_model="llama3.1:8b",
            ollama_base_url="http://localhost:11434",
            gemini_api_key="fake",
            groq_api_key="",
            temperature=0.2,
            max_tokens=512,
            timeout_seconds=30,
        ),
        embedding=EmbeddingSettings(model_name="fake", device="cpu", batch_size=8),
        vector_store=VectorStoreSettings(persist_dir=Path("store/chroma"), collection_name="test"),
        ingest=IngestSettings(
            docs_dir=Path("docs"),
            manifest_path=Path("store/manifest.json"),
            chunk_target_tokens=300,
            chunk_min_tokens=100,
            chunk_max_tokens=400,
            chunk_overlap_ratio=0.1,
        ),
        retrieval=RetrievalSettings(top_k=5, min_relevance_score=0.35),
        semantic_cache=SemanticCacheSettings(enabled=cache_enabled, similarity_threshold=0.97),
        web_search=WebSearchSettings(enabled=True, max_results=5),
    )


def test_web_search_bypasses_out_of_scope_and_cache() -> None:
    # Normally "cricket score" hits _OUT_OF_SCOPE_RE, but web_search=True allows it.
    assert (
        classify_intent("What is today's cricket score?", [], 0.35, web_search=False)
        == IntentType.OUT_OF_SCOPE
    )
    assert (
        classify_intent("What is today's cricket score?", [], 0.35, web_search=True)
        == IntentType.TECHNICAL_KNOWLEDGE
    )

    cached = AnswerResult(
        answer="Old cached answer",
        citations=[],
        found=True,
        intent=IntentType.TECHNICAL_KNOWLEDGE,
    )
    cache = _FakeCache(cached)
    web_client = _FakeWebClient(
        [
            WebSearchResult(
                title="Live Cricket Score",
                url="https://example.com/cricket",
                snippet="India 250/3 in 40 overs.",
            )
        ]
    )
    llm = _CaptureLLM("India is currently 250/3 [notes::c99]. See https://example.com/cricket")

    result = answer_question(
        "What is today's cricket score?",
        _FakeRetriever(),
        llm,
        _settings(cache_enabled=True),
        cache=cache,
        web_search=True,
        web_client=web_client,
    )

    assert cache.lookup_called is False
    assert cache.store_called is False
    assert web_client.queries == ["What is today's cricket score?"]
    assert "Web Search Results:" in llm.last_user
    assert "https://example.com/cricket" in llm.last_user
    # Fake [notes::c99] is stripped because TECHNICAL_KNOWLEDGE has empty doc validation pool
    assert "[notes::c99]" not in result.answer
    assert "notes::c99" in result.invalid_citations
    assert len(result.web_sources) == 1
    assert result.web_sources[0].url == "https://example.com/cricket"


def test_web_search_preserves_doc_citations_when_doc_grounded() -> None:
    doc_chunk = RetrievedChunk(
        chunk=Chunk(
            chunk_id="notes::c1",
            source_file="notes.md",
            section_title="Overview",
            text="FastAPI uses Pydantic v2.",
            page=None,
            doc_type="md",
            date_added="2026-12-23T00:00:00Z",
        ),
        score=0.92,
    )
    web_results = [
        WebSearchResult(
            title="FastAPI Docs",
            url="https://fastapi.tiangolo.com/",
            snippet="FastAPI 0.115 release notes.",
        )
    ]
    sys_p, usr_p = build_prompts(
        "Summarize FastAPI updates",
        IntentType.DOCUMENT_GROUNDED,
        [doc_chunk],
        web_results=web_results,
    )
    assert "Web Search Guidance:" in sys_p
    assert "Web Search Results:" in usr_p
    assert "FastAPI Docs" in usr_p
