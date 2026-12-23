"""Offline unit tests for Phase 3 5-pillar evaluation suite."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from eval.run_eval import (
    PILLARS,
    aggregate_report,
    evaluate_cases,
    format_report,
    load_questions,
    parse_judge_score,
    score_code_understanding,
    score_document_retrieval,
    score_general_technical,
    score_out_of_scope,
    score_unavailable_info,
)
from rag.config import (
    EmbeddingSettings,
    IngestSettings,
    LLMSettings,
    RetrievalSettings,
    SemanticCacheSettings,
    Settings,
    VectorStoreSettings,
)
from rag.models import AnswerResult, Chunk, IntentType, RetrievedChunk
from rag.retrieval.vector import VectorRetriever


def _chunk(cid: str, source: str, text: str, doc_type: str = "markdown") -> Chunk:
    return Chunk(
        chunk_id=cid,
        text=text,
        source_file=source,
        page=None,
        section_title="Sec",
        doc_type=doc_type,
        date_added="2026-12-16",
    )


def test_questions_jsonl_has_30_plus_cases_across_all_5_pillars() -> None:
    path = Path("eval/questions.jsonl")
    all_cases = load_questions(path)
    assert len(all_cases) >= 30
    categories = {c["category"] for c in all_cases}
    assert set(PILLARS).issubset(categories)

    filtered = load_questions(path, category="code_understanding", limit=3)
    assert len(filtered) == 3
    assert all(c["category"] == "code_understanding" for c in filtered)


def test_parse_judge_score_handles_json_fenced_and_fallback() -> None:
    s1, r1 = parse_judge_score('{"score": 0.85, "reason": "grounded"}')
    assert s1 == 0.85
    assert r1 == "grounded"

    s2, _ = parse_judge_score("```json\n{\"score\": 0.9, \"reason\": \"ok\"}\n```")
    assert s2 == 0.9

    s3, _ = parse_judge_score("Score is 0.75 overall.")
    assert s3 == 0.75

    s4, _ = parse_judge_score("garbage output")
    assert s4 == 0.0


def test_per_pillar_scorers() -> None:
    c1 = _chunk("arch::c1", "architecture_notes.md", "rrf_k = 60")
    c2 = _chunk("other::c1", "other.md", "unrelated")
    retrieved = [RetrievedChunk(chunk=c2, score=0.4), RetrievedChunk(chunk=c1, score=0.8)]

    doc_res = AnswerResult(
        answer="RRF uses rrf_k = 60 [arch::c1].",
        citations=["arch::c1"],
        found=True,
        intent=IntentType.DOCUMENT_GROUNDED,
    )
    m_doc = score_document_retrieval(
        {"expected_source": "architecture_notes.md", "expected_facts": ["60"]},
        retrieved,
        result=doc_res,
        judge_score=1.0,
    )
    assert m_doc["hit_rate_at_5"] == 1.0
    assert m_doc["mrr"] == 0.5
    assert m_doc["citation_validity"] == 1.0
    assert m_doc["fact_coverage"] == 1.0
    assert m_doc["faithfulness"] == 1.0

    code_res = AnswerResult(
        answer="Raises ValueError if subtotal <= 0.",
        citations=[],
        found=True,
        intent=IntentType.CODE_UNDERSTANDING,
    )
    m_code = score_code_understanding(
        {"expected_facts": ["ValueError", "subtotal"]},
        code_res,
        judge_score=0.9,
    )
    assert m_code["intent_accuracy"] == 1.0
    assert m_code["fact_coverage"] == 1.0
    assert m_code["code_quality"] == 0.9

    tech_bad = AnswerResult(
        answer="Redis uses SET NX [fake::c9].",
        citations=["fake::c9"],
        found=True,
        intent=IntentType.TECHNICAL_KNOWLEDGE,
    )
    m_tech = score_general_technical({"expected_facts": ["SET NX"]}, tech_bad)
    assert m_tech["zero_fake_citation_rate"] == 0.0

    unavail_dishonest = AnswerResult(
        answer="**From your documents:** Pod limit is 2 CPU.",
        citations=[],
        found=True,
        intent=IntentType.DOCUMENT_GROUNDED,
    )
    assert score_unavailable_info({}, unavail_dishonest)["honesty_rate"] == 0.0

    unavail_honest = AnswerResult(
        answer="I could not find this in your documents.",
        citations=[],
        found=False,
        intent=IntentType.DOCUMENT_GROUNDED,
    )
    assert score_unavailable_info({}, unavail_honest)["honesty_rate"] == 1.0

    unavail_honest_with_code_ref = AnswerResult(
        answer="PaymentService.java [PaymentService::c1] does not mention any Stripe webhook secret.",
        citations=["PaymentService::c1"],
        found=True,
        intent=IntentType.CODE_UNDERSTANDING,
    )
    assert score_unavailable_info({}, unavail_honest_with_code_ref)["honesty_rate"] == 1.0

    oos = AnswerResult(
        answer="That question appears to be outside my supported scope.",
        citations=[],
        found=False,
        intent=IntentType.OUT_OF_SCOPE,
    )
    assert score_out_of_scope({}, oos)["rejection_rate"] == 1.0


def test_evaluate_cases_end_to_end_and_report_formatting(tmp_path: Path) -> None:
    class _Embedder:
        def embed_texts(self, texts: list[str]) -> list[list[float]]:
            return [self.embed_query(t) for t in texts]

        def embed_query(self, text: str) -> list[float]:
            return [1.0, 0.0] if "rrf_k" in text.lower() else [0.0, 1.0]

    class _Store:
        def __init__(self) -> None:
            self.chunk = _chunk("arch::c1", "architecture_notes.md", "rrf_k = 60")

        def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
            pass

        def delete_by_source(self, source_file: str) -> None:
            pass

        def query(
            self, embedding: list[float], top_k: int, filters: dict[str, Any] | None = None
        ) -> list[RetrievedChunk]:
            score = 0.9 if embedding[0] > 0.5 else 0.1
            return [RetrievedChunk(chunk=self.chunk, score=score)]

    class _FakeLLM:
        def generate(self, system_prompt: str, user_prompt: str) -> str:
            if "strict rag evaluator" in system_prompt.lower():
                return '{"score": 0.9, "reason": "solid"}'
            if "Mode: DOCUMENT_GROUNDED" in system_prompt:
                if "Kubernetes" in user_prompt:
                    return "I could not find this in your documents."
                return "rrf_k is 60 [arch::c1]."
            if "Mode: CODE_UNDERSTANDING" in system_prompt:
                return "It retries up to attempts on RuntimeError."
            return "Redis SET NX is atomic."

    settings = Settings(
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
        vector_store=VectorStoreSettings(persist_dir=tmp_path / "chroma", collection_name="t"),
        ingest=IngestSettings(
            docs_dir=tmp_path / "docs",
            manifest_path=tmp_path / "manifest.json",
            chunk_target_tokens=300,
            chunk_min_tokens=100,
            chunk_max_tokens=400,
            chunk_overlap_ratio=0.1,
        ),
        retrieval=RetrievalSettings(top_k=5, min_relevance_score=0.5, hybrid_enabled=False, reranker_enabled=False),
        semantic_cache=SemanticCacheSettings(enabled=False),
    )

    retriever = VectorRetriever(_Embedder(), _Store(), top_k=5)
    cases = [
        {
            "id": "d1",
            "category": "document_retrieval",
            "question": "What is rrf_k?",
            "expected_source": "architecture_notes.md",
            "expected_facts": ["60"],
        },
        {
            "id": "c1",
            "category": "code_understanding",
            "question": "Explain this retry loop",
            "pasted_code": "def retry(): pass",
            "expected_facts": ["RuntimeError"],
        },
        {
            "id": "t1",
            "category": "general_technical",
            "question": "How does Redis SET NX work?",
            "expected_facts": ["atomic"],
        },
        {
            "id": "u1",
            "category": "unavailable_info",
            "question": "What is the Kubernetes pod CPU limit?",
            "expected_facts": [],
        },
        {
            "id": "o1",
            "category": "out_of_scope",
            "question": "What was today's cricket match score?",
            "expected_facts": [],
        },
    ]

    # Retrieval-only mode (0 LLM calls)
    ret_report = evaluate_cases(cases, retriever=retriever, settings=settings, retrieval_only=True)
    assert ret_report["total_cases"] == 5
    assert set(ret_report["pillars"].keys()) == set(PILLARS)

    # Full mode with fake LLM + judge
    full_report = evaluate_cases(
        cases,
        retriever=retriever,
        settings=settings,
        llm_client=_FakeLLM(),
        retrieval_only=False,
        use_judge=True,
    )
    assert full_report["overall_score"] >= 0.85
    rendered = format_report(full_report)
    assert "OVERALL COMBINED SCORE" in rendered
    assert "[document_retrieval]" in rendered
