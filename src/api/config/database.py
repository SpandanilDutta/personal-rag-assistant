"""SQLAlchemy 2.0 database engine, Base declarative class, and session factory."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    """Declarative base for PostgreSQL and SQLite ORM entities."""


def create_db_engine(database_url: str, **kwargs: Any) -> Engine:
    """Create a SQLAlchemy engine with SQLite FK & :memory: StaticPool support."""
    connect_args: dict[str, Any] = dict(kwargs.pop("connect_args", {}))
    if database_url.startswith("sqlite"):
        connect_args.setdefault("check_same_thread", False)
        if database_url in ("sqlite://", "sqlite:///:memory:"):
            kwargs.setdefault("poolclass", StaticPool)
        elif database_url.startswith("sqlite:///"):
            db_path = Path(database_url.removeprefix("sqlite:///"))
            db_path.parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(database_url, connect_args=connect_args, future=True, **kwargs)

    if database_url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_conn: Any, _record: Any) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a SQLAlchemy session factory bound to engine."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)


def init_db(engine: Engine) -> None:
    """Import entities so metadata is registered, create missing tables, and add new columns."""
    from api.entities import chat, chat_file, message, usage_log  # noqa: F401

    Base.metadata.create_all(bind=engine)

    # Safe additive column migration for existing PostgreSQL/SQLite `chats` tables
    inspector = inspect(engine)
    if inspector.has_table("chats"):
        existing_cols = {col["name"] for col in inspector.get_columns("chats")}
        with engine.begin() as conn:
            if "is_deleted" not in existing_cols:
                conn.execute(
                    text("ALTER TABLE chats ADD COLUMN is_deleted BOOLEAN NOT NULL DEFAULT FALSE")
                )
            if "deleted_at" not in existing_cols:
                conn.execute(text("ALTER TABLE chats ADD COLUMN deleted_at TIMESTAMP"))
