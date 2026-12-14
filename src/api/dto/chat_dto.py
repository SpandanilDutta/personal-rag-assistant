"""Pydantic v2 DTOs for chat endpoints."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from api.dto.ask_dto import MessageOut
from api.dto.file_dto import ChatFileOut


class ChatCreateRequest(BaseModel):
    title: str = Field(default="New Chat", max_length=255)


class ChatRenameRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)


class ChatSummary(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class ChatDetailOut(BaseModel):
    chat: ChatSummary
    files: list[ChatFileOut]
    messages: list[MessageOut]
