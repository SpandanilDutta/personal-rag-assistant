"""RAG question-answering service scoped by chat_id and persisted in messages."""

from __future__ import annotations

from api.dto.ask_dto import AskRequest, AskResponse, CitationOut
from api.exceptions.handlers import NotFoundError
from api.repositories.chat_repository import ChatRepository
from api.repositories.message_repository import MessageRepository
from rag.config import Settings
from rag.generation.answer import answer_question
from rag.interfaces import Embedder, KeywordIndex, LLMClient, Reranker, SemanticCache, VectorStore
from rag.retrieval.hybrid import HybridRetriever
from rag.retrieval.vector import VectorRetriever


class AskService:
    """Orchestrates chat_id-scoped RAG retrieval, LLM generation, and message persistence."""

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

    def ask(self, chat_id: str, body: AskRequest) -> AskResponse:
        if self._chat_repo.get_by_id(chat_id) is None:
            raise NotFoundError("Chat not found.")

        recent_rows = self._message_repo.list_by_chat(chat_id)[-6:]
        chat_history = [(m.role, m.content) for m in recent_rows]

        self._message_repo.add(
            chat_id=chat_id,
            role="user",
            content=body.question,
            pasted_code=body.pasted_code,
        )

        vector_retriever = VectorRetriever(
            self._embedder, self._vector_store, top_k=self._settings.retrieval.top_k
        )
        retriever: VectorRetriever | HybridRetriever = (
            HybridRetriever(
                vector_retriever,
                self._keyword_index,
                top_k=self._settings.retrieval.top_k,
                candidate_top_k=self._settings.retrieval.candidate_top_k,
                rrf_k=self._settings.retrieval.rrf_k,
                reranker=self._reranker,
            )
            if self._keyword_index is not None and self._settings.retrieval.hybrid_enabled
            else vector_retriever
        )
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
        )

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

        return AskResponse(
            answer=result.answer,
            found=result.found,
            intent=result.intent.value,
            provider_used=result.provider_used,
            cache_hit=result.cache_hit,
            citations=[CitationOut(**c) for c in citations_payload],
            invalid_citations=result.invalid_citations,
            message_id=msg_row.id,
        )
