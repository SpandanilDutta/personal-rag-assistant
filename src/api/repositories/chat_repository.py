"""Database queries for the `chats` table."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from api.entities.chat import ChatRow


class ChatRepository:
    """CRUD repository for ChatRow."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def list_all(self) -> list[ChatRow]:
        with self._session_factory() as session:
            stmt = select(ChatRow).order_by(ChatRow.updated_at.desc())
            return list(session.scalars(stmt).all())

    def create(self, title: str) -> ChatRow:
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

    def get_by_id(self, chat_id: str) -> ChatRow | None:
        with self._session_factory() as session:
            return session.get(ChatRow, chat_id)

    def delete(self, chat_id: str) -> bool:
        with self._session_factory() as session:
            row = session.get(ChatRow, chat_id)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True

    def touch(self, chat_id: str) -> None:
        with self._session_factory() as session:
            row = session.get(ChatRow, chat_id)
            if row is not None:
                row.updated_at = datetime.now(timezone.utc)
                session.commit()
