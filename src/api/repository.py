"""Database repository encapsulating chat, file, and message persistence."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from api.db import ChatFileRow, ChatRow, MessageRow


class ChatRepository:
    """Relational CRUD repository backed by SQLAlchemy Session."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def list_chats(self) -> list[ChatRow]:
        with self._session_factory() as session:
            stmt = select(ChatRow).order_by(ChatRow.updated_at.desc())
            return list(session.scalars(stmt).all())

    def create_chat(self, title: str) -> ChatRow:
        now = datetime.now(timezone.utc)
        row = ChatRow(
            id=str(uuid.uuid4()),
            title=title.strip() or "New Chat",
            created_at=now,
            updated_at=now,
        )
        with self._session_factory() as session:
            session.add(row)
            session.commit()
            session.refresh(row)
            return row

    def get_chat(self, chat_id: str) -> ChatRow | None:
        with self._session_factory() as session:
            return session.get(ChatRow, chat_id)

    def delete_chat(self, chat_id: str) -> bool:
        with self._session_factory() as session:
            row = session.get(ChatRow, chat_id)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True

    def add_file(
        self,
        *,
        chat_id: str,
        filename: str,
        s3_key: str,
        storage_backend: str,
        sha256: str,
        doc_type: str,
        chunk_count: int,
    ) -> ChatFileRow:
        now = datetime.now(timezone.utc)
        row = ChatFileRow(
            id=str(uuid.uuid4()),
            chat_id=chat_id,
            filename=filename,
            s3_key=s3_key,
            storage_backend=storage_backend,
            sha256=sha256,
            doc_type=doc_type,
            chunk_count=chunk_count,
            created_at=now,
        )
        with self._session_factory() as session:
            session.add(row)
            chat = session.get(ChatRow, chat_id)
            if chat is not None:
                chat.updated_at = now
            session.commit()
            session.refresh(row)
            return row

    def list_files(self, chat_id: str) -> list[ChatFileRow]:
        with self._session_factory() as session:
            stmt = (
                select(ChatFileRow)
                .where(ChatFileRow.chat_id == chat_id)
                .order_by(ChatFileRow.created_at.asc())
            )
            return list(session.scalars(stmt).all())

    def get_file(self, chat_id: str, file_id: str) -> ChatFileRow | None:
        with self._session_factory() as session:
            stmt = select(ChatFileRow).where(
                ChatFileRow.id == file_id, ChatFileRow.chat_id == chat_id
            )
            return session.scalars(stmt).first()

    def delete_file(self, chat_id: str, file_id: str) -> ChatFileRow | None:
        with self._session_factory() as session:
            stmt = select(ChatFileRow).where(
                ChatFileRow.id == file_id, ChatFileRow.chat_id == chat_id
            )
            row = session.scalars(stmt).first()
            if row is None:
                return None
            session.delete(row)
            chat = session.get(ChatRow, chat_id)
            if chat is not None:
                chat.updated_at = datetime.now(timezone.utc)
            session.commit()
            return row

    def add_message(
        self,
        *,
        chat_id: str,
        role: str,
        content: str,
        pasted_code: str | None = None,
        citations: list[dict[str, Any]] | None = None,
        intent: str = "",
        provider_used: str = "",
    ) -> MessageRow:
        now = datetime.now(timezone.utc)
        row = MessageRow(
            id=str(uuid.uuid4()),
            chat_id=chat_id,
            role=role,
            content=content,
            pasted_code=pasted_code,
            citations_json=json.dumps(citations or []),
            intent=intent,
            provider_used=provider_used,
            created_at=now,
        )
        with self._session_factory() as session:
            session.add(row)
            chat = session.get(ChatRow, chat_id)
            if chat is not None:
                chat.updated_at = now
            session.commit()
            session.refresh(row)
            return row

    def list_messages(self, chat_id: str) -> list[MessageRow]:
        with self._session_factory() as session:
            stmt = (
                select(MessageRow)
                .where(MessageRow.chat_id == chat_id)
                .order_by(MessageRow.created_at.asc())
            )
            return list(session.scalars(stmt).all())
