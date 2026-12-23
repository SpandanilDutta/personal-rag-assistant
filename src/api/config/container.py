"""Dependency container initializing Settings, Embedder, Chroma, S3, LLMClient, and services."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.engine import Engine

from api.config.database import create_db_engine, create_session_factory, init_db
from api.repositories.chat_repository import ChatRepository
from api.repositories.file_repository import FileRepository
from api.repositories.message_repository import MessageRepository
from api.repositories.usage_repository import UsageRepository
from api.services.ask_service import AskService
from api.services.chat_service import ChatService
from api.services.file_service import FileService
from api.services.usage_service import UsageService
from rag.config import Settings
from rag.interfaces import (
    Embedder,
    FileStorage,
    KeywordIndex,
    LLMClient,
    Reranker,
    SemanticCache,
    VectorStore,
    WebSearchClient,
)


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


@dataclass
class AppContainer:
    """Holds singleton runtime dependencies and layered services."""

    settings: Settings
    chat_service: ChatService
    file_service: FileService
    ask_service: AskService
    usage_service: UsageService


def build_container(
    *,
    settings: Settings,
    engine: Engine | None = None,
    embedder: Embedder | None = None,
    vector_store: VectorStore | None = None,
    storage: FileStorage | None = None,
    cache: SemanticCache | None = None,
    llm_client: LLMClient | None = None,
    keyword_index: KeywordIndex | None = None,
    reranker: Reranker | None = None,
    web_client: WebSearchClient | None = None,
) -> AppContainer:
    """Construct AppContainer once during FastAPI lifespan startup."""
    active_engine = engine or create_db_engine(settings.api.database_url)
    init_db(active_engine)
    session_factory = create_session_factory(active_engine)

    chat_repo = ChatRepository(session_factory)
    file_repo = FileRepository(session_factory)
    message_repo = MessageRepository(session_factory)
    usage_repo = UsageRepository(session_factory)
    usage_service = UsageService(usage_repo=usage_repo, settings=settings)

    if embedder is None:
        from rag.adapters.embedder_st import SentenceTransformerEmbedder

        embedder = SentenceTransformerEmbedder(
            model_name=settings.embedding.model_name,
            device=settings.embedding.device,
            batch_size=settings.embedding.batch_size,
        )

    if vector_store is None:
        from rag.adapters.store_chroma import ChromaVectorStore

        vector_store = ChromaVectorStore(
            persist_dir=settings.vector_store.persist_dir,
            collection_name=settings.vector_store.collection_name,
        )

    active_storage = storage or _build_storage(settings)

    active_cache = cache
    if active_cache is None and settings.semantic_cache.enabled:
        from rag.adapters.cache_chroma import ChromaSemanticCache

        active_cache = ChromaSemanticCache(
            persist_dir=settings.vector_store.persist_dir,
            collection_name=settings.semantic_cache.collection_name,
            ttl_seconds=settings.semantic_cache.ttl_seconds,
        )

    if llm_client is None:
        from rag.cli import create_llm_client

        llm_client = create_llm_client(settings)

    active_keyword_index = keyword_index
    if active_keyword_index is None and settings.retrieval.hybrid_enabled:
        from rag.adapters.bm25_index import BM25KeywordIndex

        active_keyword_index = BM25KeywordIndex(persist_path=settings.retrieval.bm25_path)

    active_reranker = reranker
    if active_reranker is None and settings.retrieval.reranker_enabled:
        from rag.adapters.reranker_st import CrossEncoderReranker

        active_reranker = CrossEncoderReranker(
            model_name=settings.retrieval.reranker_model,
            device=settings.embedding.device,
        )

    active_web_client = web_client
    if active_web_client is None and settings.web_search.enabled:
        from rag.adapters.web_search_ddg import DuckDuckGoSearchClient

        active_web_client = DuckDuckGoSearchClient()

    return AppContainer(
        settings=settings,
        chat_service=ChatService(
            chat_repo=chat_repo,
            file_repo=file_repo,
            message_repo=message_repo,
            storage=active_storage,
            vector_store=vector_store,
            cache=active_cache,
            keyword_index=active_keyword_index,
        ),
        file_service=FileService(
            settings=settings,
            chat_repo=chat_repo,
            file_repo=file_repo,
            storage=active_storage,
            embedder=embedder,
            vector_store=vector_store,
            cache=active_cache,
            keyword_index=active_keyword_index,
        ),
        ask_service=AskService(
            settings=settings,
            chat_repo=chat_repo,
            message_repo=message_repo,
            embedder=embedder,
            vector_store=vector_store,
            llm_client=llm_client,
            cache=active_cache,
            keyword_index=active_keyword_index,
            reranker=active_reranker,
            web_client=active_web_client,
            usage_service=usage_service,
        ),
        usage_service=usage_service,
    )
