"""Offline unit tests for Semantic Caching, context isolation, and ingest invalidation."""

from __future__ import annotations

import math
from dataclasses import replace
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
    load_settings,
)
from rag.generation.answer import answer_question
from rag.ingest.pipeline import get_corpus_version, run_ingest
from rag.models import AnswerResult, Chunk, RetrievedChunk
from rag.retrieval.vector import VectorRetriever


class FakeEmbedder:
    """Tracks embed_query call count and maps texts to 2D unit vectors."""

    def __init__(self) -> None:
        self.query_embed_calls = 0

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        self.query_embed_calls += 1
        return self._vec(text)

    @staticmethod
    def _vec(text: str) -> list[float]:
        lower = text.lower()
        if "chroma" in lower or "vector" in lower:
            # Slight variation for paraphrased wording while keeping cosine > 0.98
            if "stored" in lower or "persist" in lower:
                return [0.995, 0.10]
            return [1.0, 0.0]
        return [0.0, 1.0]


class FakeVectorStore:
    def __init__(self) -> None:
        self._items: dict[str, tuple[Chunk, list[float]]] = {}

    def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        for c, emb in zip(chunks, embeddings, strict=True):
            self._items[c.chunk_id] = (c, emb)

    def delete_by_source(self, source_file: str) -> None:
        for cid in [k for k, (c, _) in self._items.items() if c.source_file == source_file]:
            del self._items[cid]

    def query(
        self,
        embedding: list[float],
        top_k: int,
        filters: dict[str, Any] | None = None,
    ) -> list[RetrievedChunk]:
        out: list[RetrievedChunk] = []
        for c, emb in self._items.values():
            score = _cosine(embedding, emb)
            out.append(RetrievedChunk(chunk=c, score=score))
        out.sort(key=lambda r: r.score, reverse=True)
        return out[:top_k]


class FakeSemanticCache:
    """In-memory SemanticCache implementing cosine threshold + context_key matching."""

    def __init__(self) -> None:
        self.entries: list[tuple[list[float], str, AnswerResult]] = []
        self.cleared_count = 0

    def lookup(
        self,
        query_embedding: list[float],
        *,
        threshold: float,
        context_key: str,
    ) -> AnswerResult | None:
        best_score = -1.0
        best_result: AnswerResult | None = None
        for emb, key, result in self.entries:
            if key != context_key:
                continue
            sim = _cosine(query_embedding, emb)
            if sim >= threshold and sim > best_score:
                best_score = sim
                best_result = result
        return replace(best_result, cache_hit=True) if best_result is not None else None

    def store(
        self,
        question: str,
        query_embedding: list[float],
        result: AnswerResult,
        *,
        context_key: str,
    ) -> None:
        self.entries.append((query_embedding, context_key, result))

    def clear(self) -> None:
        self.entries.clear()
        self.cleared_count += 1


class FakeLLMClient:
    def __init__(self, reply: str = "Chroma stores vectors [notes::c1].") -> None:
        self.reply = reply
        self.calls = 0

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        self.calls += 1
        return self.reply


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return (dot / (na * nb)) if na and nb else 0.0


def _make_settings(tmp_path: Path, threshold: float = 0.92) -> Settings:
    return Settings(
        llm=LLMSettings(
            provider="gemini",
            gemini_model="gemini-3.5-flash-lite",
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
        vector_store=VectorStoreSettings(
            persist_dir=tmp_path / "store" / "chroma",
            collection_name="test",
        ),
        ingest=IngestSettings(
            docs_dir=tmp_path / "docs",
            manifest_path=tmp_path / "store" / "manifest.json",
            chunk_target_tokens=300,
            chunk_min_tokens=100,
            chunk_max_tokens=400,
            chunk_overlap_ratio=0.1,
        ),
        retrieval=RetrievalSettings(top_k=3, min_relevance_score=0.35),
        semantic_cache=SemanticCacheSettings(
            enabled=True,
            similarity_threshold=threshold,
            collection_name="semantic_cache",
            ttl_seconds=86400,
        ),
    )


def test_semantic_cache_hit_skips_llm_and_embeds_once(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path, threshold=0.92)
    embedder = FakeEmbedder()
    store = FakeVectorStore()
    chunk = Chunk(
        chunk_id="notes::c1",
        text="Chroma stores vectors locally.",
        source_file="notes.md",
        page=None,
        section_title="Storage",
        doc_type="markdown",
        date_added="2026-12-14",
    )
    store.upsert([chunk], embedder.embed_texts([chunk.text]))

    retriever = VectorRetriever(embedder, store, top_k=3)
    llm = FakeLLMClient()
    cache = FakeSemanticCache()

    # 1. First query misses cache, embeds once, calls LLM once, stores result
    res1 = answer_question("What is Chroma vector store?", retriever, llm, settings, cache=cache)
    assert res1.cache_hit is False
    assert res1.found is True
    assert llm.calls == 1
    assert embedder.query_embed_calls == 1
    assert len(cache.entries) == 1

    # 2. Paraphrased query above 0.92 hits cache, embeds once, does NOT call LLM
    res2 = answer_question("Where are vectors stored in Chroma?", retriever, llm, settings, cache=cache)
    assert res2.cache_hit is True
    assert res2.answer == res1.answer
    assert res2.citations == ["notes::c1"]
    assert llm.calls == 1
    assert embedder.query_embed_calls == 2


def test_query_below_threshold_misses_cache_and_calls_llm(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path, threshold=0.92)
    embedder = FakeEmbedder()
    store = FakeVectorStore()
    retriever = VectorRetriever(embedder, store, top_k=3)
    llm = FakeLLMClient("Redis uses locks.")
    cache = FakeSemanticCache()

    answer_question("Explain Chroma vector store", retriever, llm, settings, cache=cache)
    res2 = answer_question("How does Redis locking work?", retriever, llm, settings, cache=cache)

    assert res2.cache_hit is False
    assert llm.calls == 2


def test_different_pasted_code_or_filters_do_not_collide(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path, threshold=0.92)
    embedder = FakeEmbedder()
    retriever = VectorRetriever(embedder, FakeVectorStore(), top_k=3)
    llm = FakeLLMClient("Explanation A.")
    cache = FakeSemanticCache()

    res1 = answer_question(
        "Explain this code",
        retriever,
        llm,
        settings,
        pasted_code="def foo(): return 1",
        cache=cache,
    )
    assert res1.cache_hit is False
    assert llm.calls == 1

    # Same question, different code snippet -> must NOT hit cache
    llm.reply = "Explanation B."
    res2 = answer_question(
        "Explain this code",
        retriever,
        llm,
        settings,
        pasted_code="def bar(): return 2",
        cache=cache,
    )
    assert res2.cache_hit is False
    assert res2.answer == "Explanation B."
    assert llm.calls == 2

    # Same question, different metadata filters -> must NOT hit cache
    res3 = answer_question(
        "Explain this code",
        retriever,
        llm,
        settings,
        pasted_code="def bar(): return 2",
        filters={"doc_type": "code:python"},
        cache=cache,
    )
    assert res3.cache_hit is False
    assert llm.calls == 3


def test_out_of_scope_and_not_found_are_never_cached(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    embedder = FakeEmbedder()
    retriever = VectorRetriever(embedder, FakeVectorStore(), top_k=3)
    llm = FakeLLMClient("I could not find this in your documents.")
    cache = FakeSemanticCache()

    res_oos = answer_question("What is today's cricket score?", retriever, llm, settings, cache=cache)
    assert res_oos.found is False
    assert len(cache.entries) == 0


def test_ingest_clears_cache_and_changes_corpus_version(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    settings.ingest.docs_dir.mkdir(parents=True)
    doc_path = settings.ingest.docs_dir / "notes.md"
    doc_path.write_text("# Chroma\nChroma stores vectors.", encoding="utf-8")

    embedder = FakeEmbedder()
    store = FakeVectorStore()
    cache = FakeSemanticCache()

    summary1 = run_ingest(settings, embedder, store, semantic_cache=cache)
    assert summary1.processed_files == 1
    assert cache.cleared_count == 1
    v1 = get_corpus_version(settings.ingest.manifest_path)

    retriever = VectorRetriever(embedder, store, top_k=3)
    llm = FakeLLMClient("Chroma stores vectors [notes::c1].")
    res1 = answer_question("What is Chroma?", retriever, llm, settings, cache=cache, corpus_version=v1)
    assert res1.cache_hit is False
    assert len(cache.entries) == 1

    # Modify document and re-ingest -> cache cleared and corpus_version changes
    doc_path.write_text("# Chroma\nChroma stores vectors and metadata.", encoding="utf-8")
    summary2 = run_ingest(settings, embedder, store, semantic_cache=cache)
    assert summary2.processed_files == 1
    assert cache.cleared_count == 2
    v2 = get_corpus_version(settings.ingest.manifest_path)
    assert v2 != v1

    res2 = answer_question("What is Chroma?", retriever, llm, settings, cache=cache, corpus_version=v2)
    assert res2.cache_hit is False
    assert llm.calls == 2


def test_load_settings_reads_semantic_cache_config() -> None:
    s = load_settings(config_path="config.yaml", env_path=None)
    assert s.semantic_cache.enabled is True
    assert s.semantic_cache.similarity_threshold == 0.97
    assert s.semantic_cache.collection_name == "semantic_cache"
    assert s.semantic_cache.ttl_seconds == 86400
