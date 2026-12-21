"""Unit tests for intent and scope routing."""

from __future__ import annotations

from rag.generation.router import classify_answer_depth, classify_intent
from rag.models import AnswerDepth, Chunk, IntentType, RetrievedChunk


def _chunk(doc_type: str = "markdown", score: float = 0.2) -> RetrievedChunk:
    return RetrievedChunk(
        chunk=Chunk(
            chunk_id="doc::c1",
            text="sample",
            source_file="doc.md",
            page=None,
            section_title="Intro",
            doc_type=doc_type,
            date_added="2026-12-10",
        ),
        score=score,
    )


def test_routes_document_grounded_when_score_meets_threshold() -> None:
    intent = classify_intent(
        "What is the chunk size in the plan?",
        [_chunk("markdown", score=0.72)],
        min_relevance_score=0.35,
    )
    assert intent == IntentType.DOCUMENT_GROUNDED


def test_does_not_reject_pasted_code_even_with_low_vector_score() -> None:
    intent = classify_intent(
        "What does @Transactional do here?",
        [_chunk("markdown", score=0.05)],
        min_relevance_score=0.35,
        pasted_code="@Transactional\npublic void saveOrder() {}",
    )
    assert intent == IntentType.CODE_UNDERSTANDING


def test_routes_uploaded_code_question_to_code_understanding() -> None:
    intent = classify_intent(
        "Explain this method and any potential bug",
        [_chunk("code:java", score=0.25)],
        min_relevance_score=0.35,
    )
    assert intent == IntentType.CODE_UNDERSTANDING


def test_routes_technical_question_without_doc_match() -> None:
    intent = classify_intent(
        "How does Redis distributed locking work?",
        [_chunk("markdown", score=0.10)],
        min_relevance_score=0.35,
    )
    assert intent == IntentType.TECHNICAL_KNOWLEDGE


def test_routes_unrelated_question_to_out_of_scope() -> None:
    intent = classify_intent(
        "What is today's cricket match score?",
        [_chunk("markdown", score=0.10)],
        min_relevance_score=0.35,
    )
    assert intent == IntentType.OUT_OF_SCOPE


def test_typos_and_followups_route_to_technical_knowledge_not_out_of_scope() -> None:
    for q in ("How does fatapi handle async?", "springboot vs django", "explain in tabular form"):
        intent = classify_intent(
            q,
            [_chunk("markdown", score=0.10)],
            min_relevance_score=0.35,
        )
        assert intent == IntentType.TECHNICAL_KNOWLEDGE


def test_followup_about_code_with_code_history_routes_to_code_understanding() -> None:
    intent = classify_intent(
        "Explain this method in tabular form",
        [],
        min_relevance_score=0.35,
        chat_history=[("user", "```python\ndef f(): return 1\n```")],
    )
    assert intent == IntentType.CODE_UNDERSTANDING


def test_strong_code_chunk_match_routes_to_code_understanding() -> None:
    intent = classify_intent(
        "How is feeCents calculated in PaymentService.charge?",
        [_chunk("code:java", score=0.78)],
        min_relevance_score=0.35,
    )
    assert intent == IntentType.CODE_UNDERSTANDING


def test_classify_answer_depth() -> None:
    assert (
        classify_answer_depth("Give me a proper analysis of Chroma vs FAISS", IntentType.TECHNICAL_KNOWLEDGE)
        == AnswerDepth.COMPARISON
    )
    assert (
        classify_answer_depth("Give me a proper analysis of Chroma internals", IntentType.TECHNICAL_KNOWLEDGE)
        == AnswerDepth.DEEP_ANALYSIS
    )
    assert (
        classify_answer_depth("What is RAG?", IntentType.TECHNICAL_KNOWLEDGE)
        == AnswerDepth.QUICK
    )
    assert (
        classify_answer_depth("Why is this failing with KeyError?", IntentType.CODE_UNDERSTANDING)
        == AnswerDepth.DEBUGGING
    )
