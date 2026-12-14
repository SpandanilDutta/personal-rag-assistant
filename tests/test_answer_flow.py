"""End-to-end query pipeline tests using in-memory fake adapters (offline)."""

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
    UserProfileSettings,
    VectorStoreSettings,
)
from rag.generation.answer import OUT_OF_SCOPE_MESSAGE, answer_question
from rag.ingest.pipeline import run_ingest
from rag.models import AnswerResult, Chunk, IntentType, RetrievedChunk
from rag.retrieval.vector import VectorRetriever


class FakeEmbedder:
    """Deterministic bag-of-characters / keyword-hash embedder for offline tests."""

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        lower = text.lower()
        return [
            1.0 if "chroma" in lower or "vector" in lower else 0.0,
            1.0 if "transactional" in lower or "java" in lower else 0.0,
            1.0 if "chunk" in lower else 0.0,
        ]


class FakeVectorStore:
    """In-memory VectorStore implementing cosine-like dot similarity."""

    def __init__(self) -> None:
        self._items: dict[str, tuple[Chunk, list[float]]] = {}

    def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        for c, emb in zip(chunks, embeddings, strict=True):
            self._items[c.chunk_id] = (c, emb)

    def delete_by_source(self, source_file: str) -> None:
        to_del = [cid for cid, (c, _) in self._items.items() if c.source_file == source_file]
        for cid in to_del:
            del self._items[cid]

    def query(
        self,
        embedding: list[float],
        top_k: int,
        filters: dict[str, Any] | None = None,
    ) -> list[RetrievedChunk]:
        scored: list[RetrievedChunk] = []
        for chunk, emb in self._items.values():
            if filters:
                if any(getattr(chunk, k, None) != v for k, v in filters.items()):
                    continue
            dot = sum(a * b for a, b in zip(embedding, emb, strict=True))
            norm_a = sum(a * a for a in embedding) ** 0.5
            norm_b = sum(b * b for b in emb) ** 0.5
            score = (dot / (norm_a * norm_b)) if norm_a and norm_b else 0.0
            scored.append(RetrievedChunk(chunk=chunk, score=score))
        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:top_k]


class FakeLLMClient:
    """Records prompts and returns a deterministic response."""

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls: list[tuple[str, str]] = []

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append((system_prompt, user_prompt))
        return self.reply


def _make_settings(tmp_path: Path) -> Settings:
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
        retrieval=RetrievalSettings(top_k=3, min_relevance_score=0.5),
    )


def test_ingest_and_document_grounded_answer_with_citation_validation(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    settings.ingest.docs_dir.mkdir(parents=True)
    (settings.ingest.docs_dir / "notes.md").write_text(
        "# Vector Store\nWe use Chroma locally for vector storage.",
        encoding="utf-8",
    )

    embedder = FakeEmbedder()
    store = FakeVectorStore()
    summary = run_ingest(settings, embedder, store)
    assert summary.processed_files == 1
    assert summary.chunks_upserted == 1

    # Second ingest skips unchanged file
    summary2 = run_ingest(settings, embedder, store)
    assert summary2.processed_files == 0
    assert summary2.skipped_files == 1

    retriever = VectorRetriever(embedder, store, top_k=3)
    llm = FakeLLMClient("Chroma is used locally [notes::c1]. Bad ref [notes::c999].")

    result = answer_question("Which vector store is used?", retriever, llm, settings)

    assert result.intent == IntentType.DOCUMENT_GROUNDED
    assert result.found is True
    assert result.citations == ["notes::c1"]
    assert result.invalid_citations == ["notes::c999"]
    assert "[notes::c999]" not in result.answer


def test_code_question_not_rejected_on_low_score(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    retriever = VectorRetriever(FakeEmbedder(), FakeVectorStore(), top_k=3)
    llm = FakeLLMClient("**General technical knowledge:** @Transactional wraps execution in a DB transaction.")

    result = answer_question(
        "What does @Transactional do?",
        retriever,
        llm,
        settings,
        pasted_code="@Transactional\npublic void save() {}",
    )

    assert result.intent == IntentType.CODE_UNDERSTANDING
    assert result.found is True
    assert len(llm.calls) == 1


def test_out_of_scope_skips_llm(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    retriever = VectorRetriever(FakeEmbedder(), FakeVectorStore(), top_k=3)
    llm = FakeLLMClient("Should never be called")

    result = answer_question("What is today's cricket score?", retriever, llm, settings)

    assert result.intent == IntentType.OUT_OF_SCOPE
    assert result.found is False
    assert result.answer == OUT_OF_SCOPE_MESSAGE
    assert llm.calls == []


def test_chat_history_and_user_profile_injected_into_prompts(tmp_path: Path) -> None:
    base = _make_settings(tmp_path)
    settings = Settings(
        llm=base.llm,
        embedding=base.embedding,
        vector_store=base.vector_store,
        ingest=base.ingest,
        retrieval=base.retrieval,
        user_profile=UserProfileSettings(
            background="Java & Spring Boot backend engineer",
            currently_learning="AI Engineering & RAG",
            experience_level="mid-senior",
            preferences="Use tables and trade-offs",
        ),
    )
    retriever = VectorRetriever(FakeEmbedder(), FakeVectorStore(), top_k=3)
    llm = FakeLLMClient("Comparison table here.")

    result = answer_question(
        "Give me that in tabular form",
        retriever,
        llm,
        settings,
        chat_history=[("user", "Compare FastAPI and Spring Boot"), ("assistant", "Both are web frameworks.")],
    )

    assert result.intent == IntentType.TECHNICAL_KNOWLEDGE
    system_prompt, user_prompt = llm.calls[0]
    assert "Java & Spring Boot backend engineer" in system_prompt
    assert "Answer Depth: COMPARISON" in system_prompt
    assert "Compare FastAPI and Spring Boot" in user_prompt


def test_semantic_cache_bypassed_when_chat_history_non_empty(tmp_path: Path) -> None:
    class _Cache:
        def __init__(self) -> None:
            self.lookup_calls = 0
            self.store_calls = 0

        def lookup(self, query_embedding: list[float], *, threshold: float, context_key: str) -> AnswerResult | None:
            self.lookup_calls += 1
            return AnswerResult(answer="cached", citations=[], found=True)

        def store(self, question: str, query_embedding: list[float], result: AnswerResult, *, context_key: str) -> None:
            self.store_calls += 1

        def clear(self) -> None:
            pass

    base = _make_settings(tmp_path)
    settings = Settings(
        llm=base.llm,
        embedding=base.embedding,
        vector_store=base.vector_store,
        ingest=base.ingest,
        retrieval=base.retrieval,
        semantic_cache=SemanticCacheSettings(enabled=True, similarity_threshold=0.97),
    )
    retriever = VectorRetriever(FakeEmbedder(), FakeVectorStore(), top_k=3)
    llm = FakeLLMClient("Fresh follow-up response.")
    cache = _Cache()

    res = answer_question(
        "Put that in tabular form",
        retriever,
        llm,
        settings,
        cache=cache,
        chat_history=[("user", "Explain Chroma"), ("assistant", "Chroma is a vector DB.")],
    )

    assert res.cache_hit is False
    assert res.answer == "Fresh follow-up response."
    assert cache.lookup_calls == 0
    assert cache.store_calls == 0
