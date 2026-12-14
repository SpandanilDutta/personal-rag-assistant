"""FastAPI application entrypoint with lifespan initialization and CORS."""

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
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.db import create_db_engine, create_session_factory, init_db
from api.repository import ChatRepository
from api.routes import router
from rag.config import Settings, load_settings
from rag.interfaces import Embedder, FileStorage, LLMClient, SemanticCache, VectorStore


def _build_storage(settings: Settings) -> FileStorage:
    from rag.adapters.storage_s3 import LocalFileStorage, S3FileStorage

    if settings.storage.backend == "s3":
        return S3FileStorage(
            bucket=settings.storage.s3_bucket,
            prefix=settings.storage.s3_prefix,
            region=settings.storage.s3_region,
            endpoint_url=settings.storage.s3_endpoint_url,
            aws_access_key_id=settings.storage.aws_access_key_id,
            aws_secret_access_key=settings.storage.aws_secret_access_key,
        )
    return LocalFileStorage(
        base_dir=settings.storage.local_dir,
        prefix=settings.storage.s3_prefix,
    )


def create_app(
    *,
    settings: Settings | None = None,
    repo: ChatRepository | None = None,
    embedder: Embedder | None = None,
    vector_store: VectorStore | None = None,
    storage: FileStorage | None = None,
    cache: SemanticCache | None = None,
    llm_client: LLMClient | None = None,
    frontend_dist_dir: Path | None = Path("frontend/dist"),
) -> FastAPI:
    """Create and configure the FastAPI application (supports dependency injection for tests)."""
    active_settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = active_settings

        if repo is not None:
            app.state.repo = repo
        else:
            engine = create_db_engine(active_settings.api.database_url)
            init_db(engine)
            app.state.repo = ChatRepository(create_session_factory(engine))

        if embedder is not None:
            app.state.embedder = embedder
        else:
            from rag.adapters.embedder_st import SentenceTransformerEmbedder

            app.state.embedder = SentenceTransformerEmbedder(
                model_name=active_settings.embedding.model_name,
                device=active_settings.embedding.device,
                batch_size=active_settings.embedding.batch_size,
            )

        if vector_store is not None:
            app.state.vector_store = vector_store
        else:
            from rag.adapters.store_chroma import ChromaVectorStore

            app.state.vector_store = ChromaVectorStore(
                persist_dir=active_settings.vector_store.persist_dir,
                collection_name=active_settings.vector_store.collection_name,
            )

        app.state.storage = storage or _build_storage(active_settings)
        if cache is not None:
            app.state.cache = cache
        elif active_settings.semantic_cache.enabled:
            from rag.adapters.cache_chroma import ChromaSemanticCache

            app.state.cache = ChromaSemanticCache(
                persist_dir=active_settings.vector_store.persist_dir,
                collection_name=active_settings.semantic_cache.collection_name,
                ttl_seconds=active_settings.semantic_cache.ttl_seconds,
            )
        else:
            app.state.cache = None

        if llm_client is not None:
            app.state.llm_client = llm_client
        else:
            from rag.cli import create_llm_client

            app.state.llm_client = create_llm_client(active_settings)
        yield

    app = FastAPI(title="Personal RAG Assistant API", version="2.0.0-alpha", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(active_settings.api.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(router)

    if frontend_dist_dir is not None and frontend_dist_dir.exists():
        app.mount("/", StaticFiles(directory=str(frontend_dist_dir), html=True), name="frontend")

    return app


def get_app() -> FastAPI:
    return create_app()


# Lazy ASGI app factory for `uvicorn src.api.main:app`
app: Any = create_app()
