"""Offline unit tests for task-complexity tiered LLM routing and fallback."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from rag.config import (
    EmbeddingSettings,
    IngestSettings,
    LLMSettings,
    RetrievalSettings,
    Settings,
    TieredRoutingSettings,
    VectorStoreSettings,
    load_settings,
)
from rag.generation.answer import answer_question
from rag.generation.llm_router import TieredLLMRouter
from rag.models import Chunk, IntentType, RetrievedChunk
from rag.retrieval.vector import VectorRetriever


class FakeTierClient:
    """In-memory fake LLMClient that records calls or raises a configured error."""

    def __init__(self, reply: str = "ok", error: Exception | None = None) -> None:
        self.reply = reply
        self.error = error
        self.calls: list[tuple[str, str]] = []

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append((system_prompt, user_prompt))
        if self.error is not None:
            raise self.error
        return self.reply


def _router_settings(short_max: int = 200, medium_max: int = 600) -> TieredRoutingSettings:
    return TieredRoutingSettings(
        enabled=True,
        short_max_chars=short_max,
        medium_max_chars=medium_max,
        fallback_order=("ollama", "groq", "gemini"),
    )


def test_routes_routine_short_task_to_ollama() -> None:
    ollama = FakeTierClient("local answer")
    groq = FakeTierClient("groq answer")
    gemini = FakeTierClient("gemini answer")

    router = TieredLLMRouter(
        providers={"ollama": ollama, "groq": groq, "gemini": gemini},
        settings=_router_settings(short_max=200, medium_max=600),
    )

    text, used = router.generate_with_metadata(
        "sys",
        "Summarize this short note.",
        intent=IntentType.TECHNICAL_KNOWLEDGE,
        retrieved_count=1,
        has_pasted_code=False,
    )

    assert text == "local answer"
    assert used == "ollama"
    assert len(ollama.calls) == 1
    assert len(groq.calls) == 0
    assert len(gemini.calls) == 0


def test_routes_medium_task_to_groq() -> None:
    ollama = FakeTierClient("local answer")
    groq = FakeTierClient("groq answer")
    gemini = FakeTierClient("gemini answer")

    router = TieredLLMRouter(
        providers={"ollama": ollama, "groq": groq, "gemini": gemini},
        settings=_router_settings(short_max=50, medium_max=500),
    )

    medium_prompt = "Explain how vector retrieval works. " * 4  # > 50 chars, <= 500 chars
    text, used = router.generate_with_metadata(
        "sys",
        medium_prompt,
        intent=IntentType.DOCUMENT_GROUNDED,
        retrieved_count=2,
        has_pasted_code=False,
    )

    assert text == "groq answer"
    assert used == "groq"
    assert len(groq.calls) == 1
    assert len(ollama.calls) == 0
    assert len(gemini.calls) == 0


def test_routes_large_context_or_complex_code_to_gemini() -> None:
    ollama = FakeTierClient("local answer")
    groq = FakeTierClient("groq answer")
    gemini = FakeTierClient("gemini answer")

    router = TieredLLMRouter(
        providers={"ollama": ollama, "groq": groq, "gemini": gemini},
        settings=_router_settings(short_max=100, medium_max=300),
    )

    # 1. Exceeds medium_max_chars -> Gemini
    text1, used1 = router.generate_with_metadata("sys", "x" * 350)
    assert text1 == "gemini answer"
    assert used1 == "gemini"

    # 2. Code understanding with pasted code -> Gemini
    text2, used2 = router.generate_with_metadata(
        "sys",
        "Explain @Transactional",
        intent=IntentType.CODE_UNDERSTANDING,
        retrieved_count=0,
        has_pasted_code=True,
    )
    assert text2 == "gemini answer"
    assert used2 == "gemini"
    assert len(gemini.calls) == 2


def test_falls_back_cleanly_when_ollama_is_down() -> None:
    ollama = FakeTierClient(error=ConnectionError("Connection refused: localhost:11434"))
    groq = FakeTierClient("fallback groq answer")
    gemini = FakeTierClient("fallback gemini answer")

    router = TieredLLMRouter(
        providers={"ollama": ollama, "groq": groq, "gemini": gemini},
        settings=_router_settings(short_max=200, medium_max=600),
        provider_labels={"ollama": "ollama:llama3.1:8b", "groq": "groq:llama-3.1-8b-instant"},
    )

    text, used = router.generate_with_metadata(
        "sys",
        "Short question",
        intent=IntentType.TECHNICAL_KNOWLEDGE,
        retrieved_count=0,
    )

    assert text == "fallback groq answer"
    assert used == "groq:llama-3.1-8b-instant"
    assert len(ollama.calls) == 1
    assert len(groq.calls) == 1
    assert len(gemini.calls) == 0


def test_raises_runtime_error_when_all_providers_fail() -> None:
    ollama = FakeTierClient(error=TimeoutError("timeout"))
    groq = FakeTierClient(error=RuntimeError("rate limit"))

    router = TieredLLMRouter(
        providers={"ollama": ollama, "groq": groq},
        settings=_router_settings(),
    )

    with pytest.raises(RuntimeError, match="All configured LLM providers failed"):
        router.generate("sys", "short")


def test_answer_question_exposes_provider_used(tmp_path: Path) -> None:
    class _Embedder:
        def embed_texts(self, texts: list[str]) -> list[list[float]]:
            return [[1.0] for _ in texts]

        def embed_query(self, text: str) -> list[float]:
            return [1.0]

    class _Store:
        def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
            pass

        def delete_by_source(self, source_file: str) -> None:
            pass

        def query(
            self, embedding: list[float], top_k: int, filters: dict[str, Any] | None = None
        ) -> list[RetrievedChunk]:
            return [
                RetrievedChunk(
                    chunk=Chunk(
                        chunk_id="doc::c1",
                        text="Chroma stores vectors locally.",
                        source_file="doc.md",
                        page=None,
                        section_title="Storage",
                        doc_type="markdown",
                        date_added="2026-12-14",
                    ),
                    score=0.9,
                )
            ]

    settings = Settings(
        llm=LLMSettings(
            provider="tiered",
            gemini_model="gemini-3.5-flash-lite",
            groq_model="llama-3.1-8b-instant",
            ollama_model="llama3.1:8b",
            ollama_base_url="http://localhost:11434",
            gemini_api_key="",
            groq_api_key="",
            temperature=0.2,
            max_tokens=512,
            timeout_seconds=30,
            tiered_routing=TieredRoutingSettings(enabled=True, short_max_chars=50, medium_max_chars=5000),
        ),
        embedding=EmbeddingSettings(model_name="fake", device="cpu", batch_size=8),
        vector_store=VectorStoreSettings(persist_dir=tmp_path / "chroma", collection_name="t"),
        ingest=IngestSettings(
            docs_dir=tmp_path / "docs",
            manifest_path=tmp_path / "manifest.json",
            chunk_target_tokens=300,
            chunk_min_tokens=100,
            chunk_max_tokens=400,
            chunk_overlap_ratio=0.1,
        ),
        retrieval=RetrievalSettings(top_k=3, min_relevance_score=0.35),
    )

    groq = FakeTierClient("Chroma is used [doc::c1].")
    router = TieredLLMRouter(
        providers={"ollama": FakeTierClient("unused"), "groq": groq},
        settings=settings.llm.tiered_routing,
        provider_labels={"groq": "groq:llama-3.1-8b-instant"},
    )
    retriever = VectorRetriever(_Embedder(), _Store(), top_k=3)

    result = answer_question("Where are vectors stored?", retriever, router, settings)

    assert result.found is True
    assert result.citations == ["doc::c1"]
    assert result.provider_used == "groq:llama-3.1-8b-instant"


def test_load_settings_reads_tiered_routing_from_config() -> None:
    s = load_settings(config_path="config.yaml", env_path=None)
    assert s.llm.tiered_routing.short_max_chars == 1800
    assert s.llm.tiered_routing.medium_max_chars == 6000
    assert s.llm.tiered_routing.fallback_order == ("ollama", "groq", "gemini")
