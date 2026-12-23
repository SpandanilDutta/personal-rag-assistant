"""Database queries for the `usage_logs` table."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from api.entities.usage_log import UsageLogRow


class UsageRepository:
    """Persistence and aggregation repository for UsageLogRow."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def add(
        self,
        *,
        chat_id: str,
        provider: str,
        model: str = "",
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int = 0,
        cache_hit: bool = False,
    ) -> UsageLogRow:
        row = UsageLogRow(
            id=str(uuid.uuid4()),
            chat_id=chat_id,
            provider=provider,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cache_hit=cache_hit,
            created_at=datetime.now(timezone.utc),
        )
        with self._session_factory() as session:
            session.add(row)
            session.commit()
            session.refresh(row)
            return row

    def aggregate_by_provider(
        self, *, since: datetime | None = None
    ) -> dict[str, dict[str, int]]:
        """Aggregate non-cached requests and token counts grouped by provider."""
        with self._session_factory() as session:
            stmt = select(
                UsageLogRow.provider,
                func.count(UsageLogRow.id),
                func.coalesce(func.sum(UsageLogRow.prompt_tokens), 0),
                func.coalesce(func.sum(UsageLogRow.completion_tokens), 0),
                func.coalesce(func.sum(UsageLogRow.total_tokens), 0),
            ).where(UsageLogRow.cache_hit.is_(False))

            if since is not None:
                stmt = stmt.where(UsageLogRow.created_at >= since)

            stmt = stmt.group_by(UsageLogRow.provider)
            rows = session.execute(stmt).all()
            return {
                str(provider): {
                    "requests": int(req_count or 0),
                    "prompt_tokens": int(p_tokens or 0),
                    "completion_tokens": int(c_tokens or 0),
                    "total_tokens": int(t_tokens or 0),
                }
                for provider, req_count, p_tokens, c_tokens, t_tokens in rows
            }
