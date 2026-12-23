"""Offline tests for token/request usage tracking and GET /api/usage."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from api.config.database import create_db_engine, init_db
from api.main import create_app
from rag.adapters.storage_s3 import LocalFileStorage
from rag.config import (
    APISettings,
    EmbeddingSettings,
    IngestSettings,
    LLMSettings,
    ProviderUsageLimit,
    RetrievalSettings,
    SemanticCacheSettings,
    Settings,
    StorageSettings,
    UsageLimitsSettings,
    VectorStoreSettings,
    WebSearchSettings,
)
from rag.models import RetrievedChunk, TokenUsage


class _FakeEmbedder:
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0]


class _FakeVectorStore:
    def upsert(self, chunks: list[Any], embeddings: list[list[float]]) -> None:
        pass

    def delete_by_source(self, source_file: str, chat_id: str | None = None) -> None:
        pass

    def delete_by_chat(self, chat_id: str) -> None:
        pass

    def query(
        self,
        embedding: list[float],
        top_k: int = 5,
        filters: dict[str, Any] | None = None,
    ) -> list[RetrievedChunk]:
        return []


class _FakeUsageLLM:
    def __init__(self) -> None:
        self.last_provider_used = "groq:llama-3.1-8b-instant"
        self.last_usage: TokenUsage | None = None

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        # Auto-title prompt returns short title without overwriting main usage expectation
        if "concise 3-6 word title" in system_prompt.lower():
            self.last_usage = TokenUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15)
            return "FastAPI Routing"
        self.last_usage = TokenUsage(prompt_tokens=120, completion_tokens=80, total_tokens=200)
        return "FastAPI uses Starlette and Pydantic for routing and validation."

    def generate_stream(self, system_prompt: str, user_prompt: str):
        self.last_usage = TokenUsage(prompt_tokens=100, completion_tokens=50, total_tokens=150)
        yield "Streamed "
        yield "answer."


def _build_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        llm=LLMSettings(
            provider="groq",
            gemini_model="gemini-2.5-flash",
            groq_model="llama-3.1-8b-instant",
            ollama_model="llama3.1:8b",
            ollama_base_url="http://localhost:11434",
            gemini_api_key="",
            groq_api_key="fake",
            temperature=0.2,
            max_tokens=512,
            timeout_seconds=30,
        ),
        embedding=EmbeddingSettings(model_name="fake", device="cpu", batch_size=8),
        vector_store=VectorStoreSettings(persist_dir=tmp_path / "chroma", collection_name="test"),
        ingest=IngestSettings(
            docs_dir=tmp_path / "docs",
            manifest_path=tmp_path / "manifest.json",
            chunk_target_tokens=300,
            chunk_min_tokens=100,
            chunk_max_tokens=400,
            chunk_overlap_ratio=0.1,
        ),
        retrieval=RetrievalSettings(
            top_k=5,
            min_relevance_score=0.35,
            hybrid_enabled=False,
            reranker_enabled=False,
        ),
        semantic_cache=SemanticCacheSettings(enabled=False),
        storage=StorageSettings(backend="local", local_dir=tmp_path / "obj"),
        api=APISettings(database_url="sqlite:///:memory:"),
        web_search=WebSearchSettings(enabled=False),
        usage_limits=UsageLimitsSettings(
            gemini=ProviderUsageLimit(requests_per_day=100, tokens_per_day=50000),
            groq=ProviderUsageLimit(requests_per_day=50, tokens_per_day=10000),
            ollama=ProviderUsageLimit(requests_per_day=0, tokens_per_day=0, unlimited=True),
        ),
    )
    engine = create_db_engine("sqlite:///:memory:")
    init_db(engine)
    app = create_app(
        settings=settings,
        engine=engine,
        embedder=_FakeEmbedder(),
        vector_store=_FakeVectorStore(),
        storage=LocalFileStorage(base_dir=tmp_path / "obj"),
        llm_client=_FakeUsageLLM(),
        frontend_dist_dir=None,
    )
    return TestClient(app)


def test_usage_endpoint_aggregates_used_and_remaining(tmp_path: Path) -> None:
    with _build_client(tmp_path) as client:
        chat_id = client.post("/api/chats", json={"title": "Usage Test"}).json()["id"]

        res1 = client.post(
            f"/api/chats/{chat_id}/ask",
            json={"question": "How does FastAPI dependency injection work?"},
        )
        assert res1.status_code == 200
        data1 = res1.json()
        assert data1["usage"] == {
            "prompt_tokens": 120,
            "completion_tokens": 80,
            "total_tokens": 200,
        }

        # Second call via SSE streaming
        res2 = client.post(
            f"/api/chats/{chat_id}/ask/stream",
            json={"question": "Explain Pydantic v2 validation"},
        )
        assert res2.status_code == 200

        usage_res = client.get("/api/usage")
        assert usage_res.status_code == 200
        providers = {p["provider"]: p for p in usage_res.json()["providers"]}

        groq = providers["groq"]
        assert groq["requests_used"] == 2
        assert groq["requests_limit"] == 50
        assert groq["requests_remaining"] == 48
        assert groq["tokens_used"] == 350
        assert groq["tokens_limit"] == 10000
        assert groq["tokens_remaining"] == 9650
        assert groq["limit_mode"] == "estimated_from_config"

        ollama = providers["ollama"]
        assert ollama["unlimited"] is True
        assert ollama["requests_remaining"] is None
        assert ollama["tokens_remaining"] is None
        assert ollama["limit_mode"] == "unlimited_local"
