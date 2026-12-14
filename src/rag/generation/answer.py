"""End-to-end query orchestrator: retrieve -> route -> prompt -> LLM -> validate."""

from __future__ import annotations

from typing import Any

from rag.config import Settings
from rag.generation.prompt import build_prompts
from rag.generation.router import classify_intent
from rag.generation.validator import validate_citations
from rag.interfaces import LLMClient
from rag.models import AnswerResult, IntentType
from rag.retrieval.vector import VectorRetriever

NOT_FOUND_MESSAGE = "I could not find this in your documents."
OUT_OF_SCOPE_MESSAGE = (
    "That question appears to be outside my supported scope. "
    "I can help with your uploaded documents, explaining source code snippets, "
    "and software/technical concepts."
)


def answer_question(
    question: str,
    retriever: VectorRetriever,
    llm_client: LLMClient,
    settings: Settings,
    *,
    pasted_code: str | None = None,
    filters: dict[str, Any] | None = None,
) -> AnswerResult:
    """Run the full context-aware RAG query pipeline and return a verified AnswerResult."""
    retrieved = retriever.retrieve(
        question,
        top_k=settings.retrieval.top_k,
        filters=filters,
    )

    intent = classify_intent(
        question,
        retrieved,
        settings.retrieval.min_relevance_score,
        pasted_code=pasted_code,
    )

    if intent == IntentType.OUT_OF_SCOPE:
        return AnswerResult(
            answer=OUT_OF_SCOPE_MESSAGE,
            citations=[],
            found=False,
            intent=IntentType.OUT_OF_SCOPE,
        )

    system_prompt, user_prompt = build_prompts(
        question,
        intent,
        retrieved,
        pasted_code=pasted_code,
    )

    generate_with_meta = getattr(llm_client, "generate_with_metadata", None)
    if callable(generate_with_meta):
        raw_answer, provider_used = generate_with_meta(
            system_prompt,
            user_prompt,
            intent=intent,
            retrieved_count=len(retrieved),
            has_pasted_code=bool(pasted_code and pasted_code.strip()),
        )
    else:
        raw_answer = llm_client.generate(system_prompt, user_prompt)
        provider_used = str(getattr(llm_client, "last_provider_used", "") or "")

    # For pure technical knowledge (no doc grounding), ensure no fake doc citations remain.
    validation_pool = [] if intent == IntentType.TECHNICAL_KNOWLEDGE else retrieved
    validation = validate_citations(raw_answer, validation_pool)

    cleaned = validation.cleaned_answer
    if intent == IntentType.DOCUMENT_GROUNDED and cleaned.strip() == NOT_FOUND_MESSAGE:
        return AnswerResult(
            answer=NOT_FOUND_MESSAGE,
            citations=[],
            found=False,
            intent=intent,
            invalid_citations=validation.invalid_citations,
            provider_used=provider_used,
        )

    found = (
        bool(validation.valid_citations)
        if intent == IntentType.DOCUMENT_GROUNDED
        else True
    )

    return AnswerResult(
        answer=cleaned,
        citations=validation.valid_citations,
        found=found,
        intent=intent,
        invalid_citations=validation.invalid_citations,
        provider_used=provider_used,
    )
