"""Pydantic v2 DTOs for RAG ask and message history endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class CitationOut(BaseModel):
    chunk_id: str
    source_file: str = ""
    page: int | None = None
    section_title: str = ""
    text: str = ""
    score: float | None = None


class TokenUsageOut(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class WebSourceOut(BaseModel):
    title: str
    url: str
    snippet: str = ""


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


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    pasted_code: str | None = None
    web_search: bool = False


class AskResponse(BaseModel):
    answer: str
    found: bool
    intent: str
    provider_used: str = ""
    cache_hit: bool = False
    citations: list[CitationOut] = Field(default_factory=list)
    invalid_citations: list[str] = Field(default_factory=list)
    message_id: str
    chat_title: str = ""
    usage: TokenUsageOut | None = None
    web_sources: list[WebSourceOut] = Field(default_factory=list)
    extra: dict[str, Any] = Field(default_factory=dict)
