"""Database queries for the `messages` table."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from api.entities.chat import ChatRow
from api.entities.message import MessageRow


class MessageRepository:
    """CRUD repository for MessageRow."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def add(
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

    def list_by_chat(self, chat_id: str) -> list[MessageRow]:
        with self._session_factory() as session:
            stmt = (
                select(MessageRow)
                .where(MessageRow.chat_id == chat_id)
                .order_by(MessageRow.created_at.asc())
            )
            return list(session.scalars(stmt).all())
