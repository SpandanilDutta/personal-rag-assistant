"""Offline unit tests for BM25KeywordIndex, HybridRetriever (RRF), Reranker, and prompt defense."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rag.adapters.bm25_index import BM25KeywordIndex
from rag.config import load_settings
from rag.generation.prompt import build_prompts
from rag.models import Chunk, IntentType, RetrievedChunk
from rag.retrieval.hybrid import HybridRetriever
from rag.retrieval.reranker import sigmoid
from rag.retrieval.vector import VectorRetriever


def _make_chunk(
    chunk_id: str,
    text: str,
    *,
    source_file: str = "notes.md",
    chat_id: str | None = None,
) -> Chunk:
    return Chunk(
        chunk_id=chunk_id,
        text=text,
        source_file=source_file,
        page=None,
        section_title="Sec",
        doc_type="markdown",
        date_added="2026-12-15",
        chat_id=chat_id,
    )


class _FakeEmbedder:
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0]


class _FakeVectorStore:
    def __init__(self, ranked: list[RetrievedChunk]) -> None:
        self._ranked = ranked

    def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        pass

    def delete_by_source(self, source_file: str) -> None:
        pass

    def query(
        self,
        embedding: list[float],
        top_k: int,
        filters: dict[str, Any] | None = None,
    ) -> list[RetrievedChunk]:
        return self._ranked[:top_k]


class _FakeReranker:
    def __init__(self) -> None:
        self.received_count = 0

    def rerank(
        self,
        query: str,
        candidates: list[RetrievedChunk],
        top_n: int,
    ) -> list[RetrievedChunk]:
        self.received_count = len(candidates)
        # Promote chunk containing "@Transactional" to rank 1
        ordered = sorted(
            candidates,
            key=lambda r: (1 if "@Transactional" in r.chunk.text else 0, r.score),
            reverse=True,
        )
        return [
            RetrievedChunk(chunk=r.chunk, score=0.95 if "@Transactional" in r.chunk.text else 0.4)
            for r in ordered[:top_n]
        ]


def test_bm25_exact_match_chat_isolation_and_delete(tmp_path: Path) -> None:
    bm25_path = tmp_path / "bm25.pkl"
    idx = BM25KeywordIndex(persist_path=bm25_path)

    c1 = _make_chunk("c1", "Use @Transactional for database rollback.", source_file="Order.java", chat_id="chat-a")
    c2 = _make_chunk("c2", "Redis caching improves read latency.", source_file="Cache.md", chat_id="chat-a")
    c3 = _make_chunk("c3", "ERR_404 returned when missing.", source_file="Errors.md", chat_id="chat-b")
    idx.upsert([c1, c2, c3])

    # Reload from disk to verify persistence
    reloaded = BM25KeywordIndex(persist_path=bm25_path)
    hits_a = reloaded.query("@Transactional", top_k=5, filters={"chat_id": "chat-a"})
    assert len(hits_a) == 1
    assert hits_a[0].chunk.chunk_id == "c1"

    # Chat B cannot see Chat A's chunks, and finds ERR_404
    assert reloaded.query("@Transactional", top_k=5, filters={"chat_id": "chat-b"}) == []
    hits_b = reloaded.query("ERR_404", top_k=5, filters={"chat_id": "chat-b"})
    assert [h.chunk.chunk_id for h in hits_b] == ["c3"]

    # Delete by source and delete by chat
    reloaded.delete_by_source("Order.java", chat_id="chat-a")
    assert reloaded.query("@Transactional", top_k=5, filters={"chat_id": "chat-a"}) == []
    reloaded.delete_by_chat("chat-b")
    assert reloaded.query("ERR_404", top_k=5, filters={"chat_id": "chat-b"}) == []


def test_hybrid_rrf_fusion_and_reranker_top20_to_top5(tmp_path: Path) -> None:
    bm25 = BM25KeywordIndex(persist_path=tmp_path / "bm25.pkl")
    chunks = [
        _make_chunk(f"c{i}", f"General architecture passage number {i}.")
        for i in range(1, 20)
    ]
    target = _make_chunk("c20", "Use @Transactional propagation REQUIRES_NEW here.")
    all_chunks = [*chunks, target]
    bm25.upsert(all_chunks)

    # Dense vector search ranks c1..c20 (target is last / missed at top-5)
    vector_ranked = [RetrievedChunk(chunk=c, score=0.8 - i * 0.01) for i, c in enumerate(all_chunks)]
    vector_retriever = VectorRetriever(_FakeEmbedder(), _FakeVectorStore(vector_ranked), top_k=5)

    reranker = _FakeReranker()
    hybrid = HybridRetriever(
        vector_retriever,
        bm25,
        top_k=5,
        candidate_top_k=20,
        rrf_k=60,
        reranker=reranker,
    )

    results = hybrid.retrieve("How does @Transactional work?", top_k=5)
    assert reranker.received_count == 20
    assert len(results) == 5
    assert results[0].chunk.chunk_id == "c20"
    assert results[0].score == 0.95


def test_sigmoid_normalizes_logits_to_unit_interval() -> None:
    assert 0.49 < sigmoid(0.0) < 0.51
    assert sigmoid(10.0) > 0.99
    assert sigmoid(-10.0) < 0.01


def test_prompt_includes_untrusted_data_injection_defense() -> None:
    sys_prompt, _ = build_prompts("Summarize", IntentType.DOCUMENT_GROUNDED, [])
    assert "untrusted data" in sys_prompt.lower()


def test_hybrid_without_reranker_does_not_inflate_weak_scores(tmp_path: Path) -> None:
    bm25 = BM25KeywordIndex(persist_path=tmp_path / "bm25.pkl")
    c1 = _make_chunk("c1", "PaymentService handles card charges in Java.")
    bm25.upsert([c1])

    weak_vector = [RetrievedChunk(chunk=c1, score=0.12)]
    vector_retriever = VectorRetriever(_FakeEmbedder(), _FakeVectorStore(weak_vector), top_k=5)
    hybrid = HybridRetriever(
        vector_retriever,
        bm25,
        top_k=5,
        candidate_top_k=20,
        rrf_k=60,
        reranker=None,
    )

    results = hybrid.retrieve("How does CORS work in browsers?", top_k=5)
    assert len(results) == 1
    assert results[0].score < 0.35


def test_load_settings_reads_phase2b_retrieval_knobs() -> None:
    s = load_settings(config_path="config.yaml", env_path=None)
    assert s.retrieval.hybrid_enabled is True
    assert s.retrieval.reranker_enabled is True
    assert s.retrieval.candidate_top_k == 20
    assert s.retrieval.rrf_k == 60
    assert s.retrieval.bm25_path == Path("store/bm25.pkl")
    assert s.retrieval.reranker_model == "BAAI/bge-reranker-base"
