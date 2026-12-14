"""Pydantic v2 DTOs for file upload, ingest, and presigned URL endpoints."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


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


class TextIngestRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1)


class UploadResponse(BaseModel):
    files: list[ChatFileOut]
    skipped: list[str] = Field(default_factory=list)


class FileUrlResponse(BaseModel):
    url: str
    storage_backend: str
