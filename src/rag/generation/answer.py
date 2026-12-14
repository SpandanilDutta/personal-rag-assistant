"""End-to-end query orchestrator: retrieve -> route -> prompt -> LLM -> validate."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from typing import Any

from rag.config import Settings
from rag.generation.prompt import build_prompts
from rag.generation.router import classify_answer_depth, classify_intent
from rag.generation.validator import validate_citations
from rag.interfaces import LLMClient, SemanticCache
from rag.models import AnswerResult, IntentType
from rag.retrieval.vector import VectorRetriever

NOT_FOUND_MESSAGE = "I could not find this in your documents."
OUT_OF_SCOPE_MESSAGE = (
    "That question appears to be outside my supported scope. "
    "I can help with your uploaded documents, explaining source code snippets, "
    "and software/technical concepts."
)


def build_cache_context_key(
    *,
    pasted_code: str | None = None,
    filters: dict[str, Any] | None = None,
    corpus_version: str = "",
) -> str:
    """Build a deterministic SHA-256 key isolating pasted code, filters, and corpus state."""
    payload = {
        "pasted_code": (pasted_code or "").strip(),
        "filters": filters or {},
        "corpus_version": corpus_version,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def answer_question(
    question: str,
    retriever: VectorRetriever,
    llm_client: LLMClient,
    settings: Settings,
    *,
    pasted_code: str | None = None,
    filters: dict[str, Any] | None = None,
    cache: SemanticCache | None = None,
    corpus_version: str = "",
    chat_history: list[tuple[str, str]] | None = None,
) -> AnswerResult:
    """Run the full context-aware RAG query pipeline and return a verified AnswerResult."""
    # Bypass semantic cache when chat_history is non-empty so follow-ups don't replay stale answers.
    use_cache = (
        cache is not None
        and settings.semantic_cache.enabled
        and not chat_history
    )
    query_embedding = retriever.embed_query(question)
    context_key = (
        build_cache_context_key(
            pasted_code=pasted_code,
            filters=filters,
            corpus_version=corpus_version,
        )
        if use_cache
        else ""
    )

    if use_cache and cache is not None:
        cached = cache.lookup(
            query_embedding,
            threshold=settings.semantic_cache.similarity_threshold,
            context_key=context_key,
        )
        if cached is not None:
            return replace(cached, cache_hit=True)

    retrieved = retriever.retrieve_with_embedding(
        query_embedding,
        top_k=settings.retrieval.top_k,
        filters=filters,
    )

    intent = classify_intent(
        question,
        retrieved,
        settings.retrieval.min_relevance_score,
        pasted_code=pasted_code,
        chat_history=chat_history,
    )

    if intent == IntentType.OUT_OF_SCOPE:
        return AnswerResult(
            answer=OUT_OF_SCOPE_MESSAGE,
            citations=[],
            found=False,
            intent=IntentType.OUT_OF_SCOPE,
        )

    depth = classify_answer_depth(question, intent, pasted_code=pasted_code)
    system_prompt, user_prompt = build_prompts(
        question,
        intent,
        retrieved,
        pasted_code=pasted_code,
        depth=depth,
        user_profile=settings.user_profile,
        chat_history=chat_history,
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

    chunk_by_id = {r.chunk.chunk_id: r for r in retrieved}
    citation_details = [
        {
            "chunk_id": cid,
            "source_file": chunk_by_id[cid].chunk.source_file,
            "page": chunk_by_id[cid].chunk.page,
            "section_title": chunk_by_id[cid].chunk.section_title,
            "text": chunk_by_id[cid].chunk.text,
            "score": round(chunk_by_id[cid].score, 4),
        }
        for cid in validation.valid_citations
        if cid in chunk_by_id
    ]

    result = AnswerResult(
        answer=cleaned,
        citations=validation.valid_citations,
        found=found,
        intent=intent,
        invalid_citations=validation.invalid_citations,
        provider_used=provider_used,
        cache_hit=False,
        citation_details=citation_details,
    )

    if (
        use_cache
        and cache is not None
        and result.found
        and result.intent != IntentType.OUT_OF_SCOPE
    ):
        cache.store(question, query_embedding, result, context_key=context_key)

    return result
