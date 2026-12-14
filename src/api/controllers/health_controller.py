"""Health check controller."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    settings = request.app.state.container.settings
    return {
        "status": "ok",
        "llm_provider": settings.llm.provider,
        "storage_backend": settings.storage.backend,
    }
