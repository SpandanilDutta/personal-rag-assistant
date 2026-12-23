"""Thin HTTP controller for LLM token and request usage summary."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

router = APIRouter(prefix="/api/usage", tags=["usage"])


@router.get("")
def get_usage(request: Request) -> dict[str, Any]:
    return request.app.state.container.usage_service.get_summary()
