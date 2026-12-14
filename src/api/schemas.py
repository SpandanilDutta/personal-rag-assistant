"""Pydantic v2 request and response schemas for the FastAPI backend."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ChatCreateRequest(BaseModel):
    title: str = Field(default="New Chat", max_length=255)


class ChatSummary(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class ChatFileOut(BaseModel):
    id: str
    chat_id: str
    filename: str
    s3_key: str
    storage_backend: str
    sha256: str
    doc_type: str
    chunk_count: int
    created_at: datetime


class CitationOut(BaseModel):
    chunk_id: str
    source_file: str = ""
    page: int | None = None
    section_title: str = ""
    text: str = ""
    score: float | None = None


class MessageOut(BaseModel):
    id: str
    chat_id: str
    role: str
    content: str
    pasted_code: str | None = None
    citations: list[CitationOut] = Field(default_factory=list)
    intent: str = ""
    provider_used: str = ""
    created_at: datetime


class ChatDetailOut(BaseModel):
    chat: ChatSummary
    files: list[ChatFileOut]
    messages: list[MessageOut]


class TextIngestRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1)


class UploadResponse(BaseModel):
    files: list[ChatFileOut]
    skipped: list[str] = Field(default_factory=list)


class FileUrlResponse(BaseModel):
    url: str
    storage_backend: str


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    pasted_code: str | None = None


class AskResponse(BaseModel):
    answer: str
    found: bool
    intent: str
    provider_used: str = ""
    cache_hit: bool = False
    citations: list[CitationOut] = Field(default_factory=list)
    invalid_citations: list[str] = Field(default_factory=list)
    message_id: str
    extra: dict[str, Any] = Field(default_factory=dict)
