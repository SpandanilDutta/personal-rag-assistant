"""FastAPI application entrypoint with lifespan container startup, CORS, and controllers."""

from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

# Ensure src/ is importable when invoked as `uvicorn src.api.main:app`
_SRC_DIR = Path(__file__).resolve().parent.parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy.engine import Engine

from api.config.container import build_container
from api.config.cors import configure_cors
from api.controllers.ask_controller import router as ask_router
from api.controllers.chat_controller import router as chat_router
from api.controllers.file_controller import router as file_router
from api.controllers.health_controller import router as health_router
from api.controllers.usage_controller import router as usage_router
from api.exceptions.handlers import register_exception_handlers
from rag.config import Settings, load_settings
from rag.interfaces import Embedder, FileStorage, LLMClient, SemanticCache, VectorStore, WebSearchClient


def create_app(
    *,
    settings: Settings | None = None,
    engine: Engine | None = None,
    embedder: Embedder | None = None,
    vector_store: VectorStore | None = None,
    storage: FileStorage | None = None,
    cache: SemanticCache | None = None,
    llm_client: LLMClient | None = None,
    web_client: WebSearchClient | None = None,
    frontend_dist_dir: Path | None = Path("frontend/dist"),
) -> FastAPI:
    """Create and configure the layered FastAPI application."""
    active_settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.container = build_container(
            settings=active_settings,
            engine=engine,
            embedder=embedder,
            vector_store=vector_store,
            storage=storage,
            cache=cache,
            llm_client=llm_client,
            web_client=web_client,
        )
        yield

    app = FastAPI(title="Personal RAG Assistant API", version="2.0.0-alpha", lifespan=lifespan)
    configure_cors(app, active_settings)
    register_exception_handlers(app)

    app.include_router(health_router)
    app.include_router(chat_router)
    app.include_router(file_router)
    app.include_router(ask_router)
    app.include_router(usage_router)

    if frontend_dist_dir is not None and frontend_dist_dir.exists():
        app.mount("/", StaticFiles(directory=str(frontend_dist_dir), html=True), name="frontend")

    return app


app: Any = create_app()
