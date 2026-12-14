"""Database queries for the `chat_files` table."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from api.entities.chat import ChatRow
from api.entities.chat_file import ChatFileRow


class FileRepository:
    """CRUD repository for ChatFileRow."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def add(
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

    def list_by_chat(self, chat_id: str) -> list[ChatFileRow]:
        with self._session_factory() as session:
            stmt = (
                select(ChatFileRow)
                .where(ChatFileRow.chat_id == chat_id)
                .order_by(ChatFileRow.created_at.asc())
            )
            return list(session.scalars(stmt).all())

    def get_by_id(self, chat_id: str, file_id: str) -> ChatFileRow | None:
        with self._session_factory() as session:
            stmt = select(ChatFileRow).where(
                ChatFileRow.id == file_id, ChatFileRow.chat_id == chat_id
            )
            return session.scalars(stmt).first()

    def delete(self, chat_id: str, file_id: str) -> ChatFileRow | None:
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
