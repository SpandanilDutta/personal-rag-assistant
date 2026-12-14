"""Chat lifecycle service orchestrating repositories, storage, and vector cleanup."""

from __future__ import annotations

import json

from api.dto.ask_dto import CitationOut, MessageOut
from api.dto.chat_dto import ChatDetailOut, ChatSummary
from api.dto.file_dto import ChatFileOut
from api.entities.chat import ChatRow
from api.entities.chat_file import ChatFileRow
from api.entities.message import MessageRow
from api.exceptions.handlers import BadRequestError, NotFoundError
from api.repositories.chat_repository import ChatRepository
from api.repositories.file_repository import FileRepository
from api.repositories.message_repository import MessageRepository
from rag.interfaces import FileStorage, KeywordIndex, SemanticCache, VectorStore


def to_chat_summary(row: ChatRow) -> ChatSummary:
    return ChatSummary(
        id=row.id,
        title=row.title,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def to_file_out(row: ChatFileRow) -> ChatFileOut:
    return ChatFileOut(
        id=row.id,
        chat_id=row.chat_id,
        filename=row.filename,
        s3_key=row.s3_key,
        storage_backend=row.storage_backend,
        sha256=row.sha256,
        doc_type=row.doc_type,
        chunk_count=row.chunk_count,
        created_at=row.created_at,
    )


def to_message_out(row: MessageRow) -> MessageOut:
    raw_cits = json.loads(row.citations_json or "[]")
    citations = [
        CitationOut(**c) if isinstance(c, dict) else CitationOut(chunk_id=str(c))
        for c in raw_cits
    ]
    return MessageOut(
        id=row.id,
        chat_id=row.chat_id,
        role=row.role,
        content=row.content,
        pasted_code=row.pasted_code,
        citations=citations,
        intent=row.intent,
        provider_used=row.provider_used,
        created_at=row.created_at,
    )


class ChatService:
    """Coordinates chat CRUD and cascade cleanup across DB, S3/local, and Chroma."""

    def __init__(
        self,
        chat_repo: ChatRepository,
        file_repo: FileRepository,
        message_repo: MessageRepository,
        storage: FileStorage,
        vector_store: VectorStore,
        cache: SemanticCache | None = None,
        keyword_index: KeywordIndex | None = None,
    ) -> None:
        self._chat_repo = chat_repo
        self._file_repo = file_repo
        self._message_repo = message_repo
        self._storage = storage
        self._vector_store = vector_store
        self._cache = cache
        self._keyword_index = keyword_index

    def list_chats(self) -> list[ChatSummary]:
        return [to_chat_summary(r) for r in self._chat_repo.list_all()]

    def create_chat(self, title: str) -> ChatSummary:
        return to_chat_summary(self._chat_repo.create(title))

    def rename_chat(self, chat_id: str, title: str) -> ChatSummary:
        cleaned = title.strip()
        if not cleaned:
            raise BadRequestError("Chat title cannot be empty.")
        row = self._chat_repo.rename(chat_id, cleaned)
        if row is None:
            raise NotFoundError("Chat not found.")
        return to_chat_summary(row)

    def get_chat_detail(self, chat_id: str) -> ChatDetailOut:
        chat = self._chat_repo.get_by_id(chat_id)
        if chat is None:
            raise NotFoundError("Chat not found.")
        files = [to_file_out(f) for f in self._file_repo.list_by_chat(chat_id)]
        messages = [to_message_out(m) for m in self._message_repo.list_by_chat(chat_id)]
        return ChatDetailOut(chat=to_chat_summary(chat), files=files, messages=messages)

    def delete_chat(self, chat_id: str) -> None:
        chat = self._chat_repo.get_by_id(chat_id)
        if chat is None:
            raise NotFoundError("Chat not found.")

        files = self._file_repo.list_by_chat(chat_id)
        for f in files:
            self._storage.delete(f.s3_key)

        delete_by_chat = getattr(self._vector_store, "delete_by_chat", None)
        if callable(delete_by_chat):
            delete_by_chat(chat_id)
        else:
            for f in files:
                self._vector_store.delete_by_source(f.filename)

        self._chat_repo.soft_delete(chat_id)
        if self._keyword_index is not None:
            self._keyword_index.delete_by_chat(chat_id)
        if self._cache is not None:
            self._cache.clear()
