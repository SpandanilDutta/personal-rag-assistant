"""RAG question-answering service with auto-titling and SSE token streaming."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from typing import Any

from api.dto.ask_dto import AskRequest, AskResponse, CitationOut, TokenUsageOut, WebSourceOut
from api.exceptions.handlers import NotFoundError
from api.repositories.chat_repository import ChatRepository
from api.repositories.message_repository import MessageRepository
from api.services.usage_service import UsageService
from rag.config import Settings
from rag.generation.answer import answer_question, stream_answer_question
from rag.interfaces import (
    Embedder,
    KeywordIndex,
    LLMClient,
    Reranker,
    SemanticCache,
    VectorStore,
    WebSearchClient,
)
from rag.models import AnswerResult
from rag.retrieval.hybrid import HybridRetriever
from rag.retrieval.vector import VectorRetriever

_DEFAULT_TITLE_RE = re.compile(r"^(?:new\s+chat|chat\s+\d+)?$", re.IGNORECASE)


def _fallback_title(question: str) -> str:
    words = question.strip().split()[:6]
    title = " ".join(words).strip(" .?!\"'")
    if len(question.strip().split()) > 6:
        title += "..."
    return title[:60] or "New Chat"


def _sse_frame(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


class AskService:
    """Orchestrates chat_id-scoped RAG retrieval, auto-title, streaming, and persistence."""

    def __init__(
        self,
        settings: Settings,
        chat_repo: ChatRepository,
        message_repo: MessageRepository,
        embedder: Embedder,
        vector_store: VectorStore,
        llm_client: LLMClient,
        cache: SemanticCache | None = None,
        keyword_index: KeywordIndex | None = None,
        reranker: Reranker | None = None,
        web_client: WebSearchClient | None = None,
        usage_service: UsageService | None = None,
    ) -> None:
        self._settings = settings
        self._chat_repo = chat_repo
        self._message_repo = message_repo
        self._embedder = embedder
        self._vector_store = vector_store
        self._llm_client = llm_client
        self._cache = cache
        self._keyword_index = keyword_index
        self._reranker = reranker
        self._web_client = web_client
        self._usage_service = usage_service

    def _build_retriever(self) -> VectorRetriever | HybridRetriever:
        vector_retriever = VectorRetriever(
            self._embedder, self._vector_store, top_k=self._settings.retrieval.top_k
        )
        if self._keyword_index is not None and self._settings.retrieval.hybrid_enabled:
            return HybridRetriever(
                vector_retriever,
                self._keyword_index,
                top_k=self._settings.retrieval.top_k,
                candidate_top_k=self._settings.retrieval.candidate_top_k,
                rrf_k=self._settings.retrieval.rrf_k,
                reranker=self._reranker,
            )
        return vector_retriever

    def _maybe_generate_title(
        self, chat_id: str, current_title: str, question: str, is_first_message: bool
    ) -> str:
        if not is_first_message or not _DEFAULT_TITLE_RE.match(current_title.strip()):
            return current_title

        new_title = ""
        try:
            raw = self._llm_client.generate(
                "Generate a concise 3-6 word title summarizing the user's question. "
                "Output ONLY the title, with no quotes or trailing punctuation.",
                question.strip()[:400],
            )
            cleaned = raw.strip().strip("\"'").splitlines()[0].strip(" .?!:")
            if cleaned and len(cleaned) <= 80:
                new_title = cleaned[:60]
        except Exception:  # noqa: BLE001 - fall back cleanly on title error
            new_title = ""

        if not new_title:
            new_title = _fallback_title(question)

        updated = self._chat_repo.rename(chat_id, new_title)
        return updated.title if updated is not None else new_title

    def ask(self, chat_id: str, body: AskRequest) -> AskResponse:
        chat = self._chat_repo.get_by_id(chat_id)
        if chat is None:
            raise NotFoundError("Chat not found.")

        all_existing = self._message_repo.list_by_chat(chat_id)
        recent_rows = all_existing[-6:]
        chat_history = [(m.role, m.content) for m in recent_rows]

        chat_title = self._maybe_generate_title(
            chat_id, chat.title, body.question, is_first_message=(len(all_existing) == 0)
        )

        self._message_repo.add(
            chat_id=chat_id,
            role="user",
            content=body.question,
            pasted_code=body.pasted_code,
        )

        retriever = self._build_retriever()
        result = answer_question(
            body.question,
            retriever,
            self._llm_client,
            self._settings,
            pasted_code=body.pasted_code,
            filters={"chat_id": chat_id},
            cache=self._cache,
            corpus_version=f"chat:{chat_id}",
            chat_history=chat_history or None,
            web_search=body.web_search,
            web_client=self._web_client,
        )

        if self._usage_service is not None:
            self._usage_service.record_result(chat_id, result)

        citations_payload = (
            result.citation_details
            if result.citation_details
            else [{"chunk_id": cid} for cid in result.citations]
        )

        msg_row = self._message_repo.add(
            chat_id=chat_id,
            role="assistant",
            content=result.answer,
            citations=citations_payload,
            intent=result.intent.value,
            provider_used=result.provider_used,
        )

        usage_out = (
            TokenUsageOut(
                prompt_tokens=result.usage.prompt_tokens,
                completion_tokens=result.usage.completion_tokens,
                total_tokens=result.usage.total_tokens,
            )
            if result.usage is not None
            else None
        )
        web_sources_out = [
            WebSourceOut(title=w.title, url=w.url, snippet=w.snippet)
            for w in result.web_sources
        ]

        return AskResponse(
            answer=result.answer,
            found=result.found,
            intent=result.intent.value,
            provider_used=result.provider_used,
            cache_hit=result.cache_hit,
            citations=[CitationOut(**c) for c in citations_payload],
            invalid_citations=result.invalid_citations,
            message_id=msg_row.id,
            chat_title=chat_title,
            usage=usage_out,
            web_sources=web_sources_out,
        )

    def ask_stream(self, chat_id: str, body: AskRequest) -> Iterator[str]:
        """Execute RAG query and yield SSE-formatted event frames."""
        chat = self._chat_repo.get_by_id(chat_id)
        if chat is None:
            raise NotFoundError("Chat not found.")

        all_existing = self._message_repo.list_by_chat(chat_id)
        recent_rows = all_existing[-6:]
        chat_history = [(m.role, m.content) for m in recent_rows]

        chat_title = self._maybe_generate_title(
            chat_id, chat.title, body.question, is_first_message=(len(all_existing) == 0)
        )

        self._message_repo.add(
            chat_id=chat_id,
            role="user",
            content=body.question,
            pasted_code=body.pasted_code,
        )

        retriever = self._build_retriever()

        def _stream() -> Iterator[str]:
            try:
                for event in stream_answer_question(
                    body.question,
                    retriever,
                    self._llm_client,
                    self._settings,
                    pasted_code=body.pasted_code,
                    filters={"chat_id": chat_id},
                    cache=self._cache,
                    corpus_version=f"chat:{chat_id}",
                    chat_history=chat_history or None,
                    web_search=body.web_search,
                    web_client=self._web_client,
                ):
                    etype = event["type"]
                    if etype == "meta":
                        yield _sse_frame(
                            "meta",
                            {
                                "intent": event["intent"],
                                "provider_used": event["provider_used"],
                                "cache_hit": event["cache_hit"],
                                "chat_title": chat_title,
                            },
                        )
                    elif etype == "token":
                        yield _sse_frame("token", {"text": event["text"]})
                    elif etype == "done":
                        result: AnswerResult = event["result"]
                        if self._usage_service is not None:
                            self._usage_service.record_result(chat_id, result)
                        citations_payload = (
                            result.citation_details
                            if result.citation_details
                            else [{"chunk_id": cid} for cid in result.citations]
                        )
                        msg_row = self._message_repo.add(
                            chat_id=chat_id,
                            role="assistant",
                            content=result.answer,
                            citations=citations_payload,
                            intent=result.intent.value,
                            provider_used=result.provider_used,
                        )
                        usage_payload = (
                            {
                                "prompt_tokens": result.usage.prompt_tokens,
                                "completion_tokens": result.usage.completion_tokens,
                                "total_tokens": result.usage.total_tokens,
                            }
                            if result.usage is not None
                            else None
                        )
                        web_sources_payload = [
                            {"title": w.title, "url": w.url, "snippet": w.snippet}
                            for w in result.web_sources
                        ]
                        yield _sse_frame(
                            "done",
                            {
                                "message_id": msg_row.id,
                                "citations": citations_payload,
                                "cleaned_answer": result.answer,
                                "found": result.found,
                                "intent": result.intent.value,
                                "provider_used": result.provider_used,
                                "cache_hit": result.cache_hit,
                                "chat_title": chat_title,
                                "usage": usage_payload,
                                "web_sources": web_sources_payload,
                            },
                        )
            except Exception as exc:  # noqa: BLE001 - surface friendly SSE error
                yield _sse_frame(
                    "error",
                    {"message": f"Unable to generate response: {exc}"},
                )

        return _stream()
