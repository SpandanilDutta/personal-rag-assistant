"""Thin HTTP controller for per-chat RAG Q&A (JSON and SSE streaming)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from api.dto.ask_dto import AskRequest, AskResponse

router = APIRouter(prefix="/api/chats/{chat_id}", tags=["ask"])


@router.post("/ask", response_model=AskResponse)
def ask_in_chat(chat_id: str, body: AskRequest, request: Request) -> AskResponse:
    return request.app.state.container.ask_service.ask(chat_id, body)


@router.post("/ask/stream")
def ask_in_chat_stream(chat_id: str, body: AskRequest, request: Request) -> StreamingResponse:
    stream = request.app.state.container.ask_service.ask_stream(chat_id, body)
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
