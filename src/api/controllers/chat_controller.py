"""Thin HTTP controller for chat CRUD endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request, status
from fastapi.responses import Response

from api.dto.chat_dto import (
    ChatCreateRequest,
    ChatDetailOut,
    ChatRenameRequest,
    ChatSummary,
)

router = APIRouter(prefix="/api/chats", tags=["chats"])


@router.get("", response_model=list[ChatSummary])
def list_chats(request: Request) -> list[ChatSummary]:
    return request.app.state.container.chat_service.list_chats()


@router.post("", response_model=ChatSummary, status_code=status.HTTP_201_CREATED)
def create_chat(body: ChatCreateRequest, request: Request) -> ChatSummary:
    return request.app.state.container.chat_service.create_chat(body.title)


@router.get("/{chat_id}", response_model=ChatDetailOut)
def get_chat(chat_id: str, request: Request) -> ChatDetailOut:
    return request.app.state.container.chat_service.get_chat_detail(chat_id)


@router.patch("/{chat_id}", response_model=ChatSummary)
def rename_chat(
    chat_id: str, body: ChatRenameRequest, request: Request
) -> ChatSummary:
    return request.app.state.container.chat_service.rename_chat(chat_id, body.title)


@router.delete("/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chat(chat_id: str, request: Request) -> Response:
    request.app.state.container.chat_service.delete_chat(chat_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
