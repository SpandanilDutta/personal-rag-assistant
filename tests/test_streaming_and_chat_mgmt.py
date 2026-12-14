"""Offline tests for soft delete, rename, AI auto-title, and SSE streaming."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from api.config.database import create_db_engine, init_db
from api.entities.chat import ChatRow
from api.main import create_app
from rag.adapters.storage_s3 import LocalFileStorage
from rag.config import (
    APISettings,
    EmbeddingSettings,
    IngestSettings,
    LLMSettings,
    RetrievalSettings,
    SemanticCacheSettings,
    Settings,
    StorageSettings,
    VectorStoreSettings,
)
from rag.models import Chunk, RetrievedChunk


class _FakeEmbedder:
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0]


class _FakeVectorStore:
    def __init__(self) -> None:
        self._items: dict[str, Chunk] = {}

    def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        for c in chunks:
            self._items[f"{c.chat_id or ''}:{c.chunk_id}"] = c

    def delete_by_source(self, source_file: str, chat_id: str | None = None) -> None:
        pass

    def delete_by_chat(self, chat_id: str) -> None:
        for k in [k for k, c in self._items.items() if c.chat_id == chat_id]:
            del self._items[k]

    def query(
        self,
        embedding: list[float],
        top_k: int,
        filters: dict[str, Any] | None = None,
    ) -> list[RetrievedChunk]:
        out: list[RetrievedChunk] = []
        for c in self._items.values():
            if filters and any(getattr(c, fk, None) != fv for fk, fv in filters.items()):
                continue
            out.append(RetrievedChunk(chunk=c, score=0.9))
        return out[:top_k]


class _StreamingFakeLLM:
    def __init__(self, *, fail_title: bool = False, fail_stream: bool = False) -> None:
        self.fail_title = fail_title
        self.fail_stream = fail_stream

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        if "concise 3-6 word title" in system_prompt.lower():
            if self.fail_title:
                raise RuntimeError("title generation failed")
            return "Redis Distributed Locking"
        return "Redis uses SET NX [doc::c1]."

    def generate_stream(self, system_prompt: str, user_prompt: str) -> Iterator[str]:
        if self.fail_stream:
            raise RuntimeError("stream failed")
        yield "Redis "
        yield "uses SET NX "
        yield "[doc::c1]."


def _build_client(
    tmp_path: Path,
    *,
    fail_title: bool = False,
    fail_stream: bool = False,
) -> tuple[TestClient, Any]:
    settings = Settings(
        llm=LLMSettings(
            provider="gemini",
            gemini_model="gemini-3.5-flash-lite",
            groq_model="llama-3.1-8b-instant",
            ollama_model="llama3.1:8b",
            ollama_base_url="http://localhost:11434",
            gemini_api_key="fake",
            groq_api_key="",
            temperature=0.2,
            max_tokens=512,
            timeout_seconds=30,
        ),
        embedding=EmbeddingSettings(model_name="fake", device="cpu", batch_size=8),
        vector_store=VectorStoreSettings(persist_dir=tmp_path / "chroma", collection_name="t"),
        ingest=IngestSettings(
            docs_dir=tmp_path / "docs",
            manifest_path=tmp_path / "manifest.json",
            chunk_target_tokens=300,
            chunk_min_tokens=100,
            chunk_max_tokens=400,
            chunk_overlap_ratio=0.1,
        ),
        retrieval=RetrievalSettings(
            top_k=3,
            min_relevance_score=0.5,
            hybrid_enabled=False,
            reranker_enabled=False,
        ),
        semantic_cache=SemanticCacheSettings(enabled=False),
        storage=StorageSettings(backend="local", local_dir=tmp_path / "uploads"),
        api=APISettings(database_url="sqlite:///:memory:"),
    )

    engine = create_db_engine("sqlite:///:memory:")
    init_db(engine)
    store = _FakeVectorStore()
    storage = LocalFileStorage(base_dir=tmp_path / "uploads", prefix="rag")
    llm = _StreamingFakeLLM(fail_title=fail_title, fail_stream=fail_stream)

    app = create_app(
        settings=settings,
        engine=engine,
        embedder=_FakeEmbedder(),
        vector_store=store,
        storage=storage,
        cache=None,
        llm_client=llm,
        frontend_dist_dir=None,
    )
    return TestClient(app), engine


def _parse_sse(raw_text: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for block in raw_text.strip().split("\n\n"):
        if not block.strip():
            continue
        ev_name = "message"
        data_str = "{}"
        for line in block.splitlines():
            if line.startswith("event:"):
                ev_name = line[6:].strip()
            elif line.startswith("data:"):
                data_str = line[5:].strip()
        events.append((ev_name, json.loads(data_str)))
    return events


def test_soft_delete_and_rename_chat(tmp_path: Path) -> None:
    client, engine = _build_client(tmp_path)
    with client:
        c1 = client.post("/api/chats", json={"title": "Initial Title"}).json()
        c2 = client.post("/api/chats", json={"title": "Keep Me"}).json()

        # Rename c1 via PATCH
        renamed = client.patch(f"/api/chats/{c1['id']}", json={"title": "Renamed Chat"})
        assert renamed.status_code == 200
        assert renamed.json()["title"] == "Renamed Chat"

        # Blank rename rejected
        assert client.patch(f"/api/chats/{c1['id']}", json={"title": "   "}).status_code == 400

        # Soft delete c1
        assert client.delete(f"/api/chats/{c1['id']}").status_code == 204
        assert client.get(f"/api/chats/{c1['id']}").status_code == 404

        listed_ids = [c["id"] for c in client.get("/api/chats").json()]
        assert listed_ids == [c2["id"]]

        # Row still exists in DB with is_deleted=True and deleted_at set
        with engine.connect() as conn:
            row = conn.execute(
                ChatRow.__table__.select().where(ChatRow.id == c1["id"])
            ).mappings().first()
            assert row is not None
            assert bool(row["is_deleted"]) is True
            assert row["deleted_at"] is not None


def test_auto_title_on_first_prompt_and_fallback(tmp_path: Path) -> None:
    client, _ = _build_client(tmp_path, fail_title=False)
    with client:
        chat = client.post("/api/chats", json={"title": "New Chat"}).json()
        res = client.post(
            f"/api/chats/{chat['id']}/ask",
            json={"question": "How does Redis distributed locking work?"},
        )
        assert res.status_code == 200
        assert res.json()["chat_title"] == "Redis Distributed Locking"
        assert client.get(f"/api/chats/{chat['id']}").json()["chat"]["title"] == "Redis Distributed Locking"

        # Follow-up should NOT overwrite the custom title
        res2 = client.post(
            f"/api/chats/{chat['id']}/ask",
            json={"question": "Give me a short table"},
        )
        assert res2.json()["chat_title"] == "Redis Distributed Locking"

    # Fallback when title LLM fails
    client_fb, _ = _build_client(tmp_path / "fb", fail_title=True)
    with client_fb:
        chat2 = client_fb.post("/api/chats", json={"title": "New Chat"}).json()
        res_fb = client_fb.post(
            f"/api/chats/{chat2['id']}/ask",
            json={"question": "Explain PostgreSQL connection pooling in detail please"},
        )
        assert res_fb.status_code == 200
        assert res_fb.json()["chat_title"].startswith("Explain PostgreSQL connection pooling")


def test_sse_stream_endpoint_emits_meta_tokens_done_and_persists(tmp_path: Path) -> None:
    client, _ = _build_client(tmp_path)
    with client:
        chat_id = client.post("/api/chats", json={"title": "New Chat"}).json()["id"]
        client.post(
            f"/api/chats/{chat_id}/ingest/text",
            json={"filename": "doc.md", "content": "# Redis\nRedis uses SET NX for locks."},
        )

        # Note: _FakeVectorStore assigns chunk_id 'doc::c1'
        resp = client.post(
            f"/api/chats/{chat_id}/ask/stream",
            json={"question": "How does Redis lock?"},
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")

        events = _parse_sse(resp.text)
        names = [name for name, _ in events]
        assert names[0] == "meta"
        assert "token" in names
        assert names[-1] == "done"

        tokens = "".join(payload["text"] for name, payload in events if name == "token")
        assert "Redis uses SET NX" in tokens

        done_payload = events[-1][1]
        assert done_payload["chat_title"] == "Redis Distributed Locking"
        assert done_payload["citations"][0]["chunk_id"] == "doc::c1"

        # Message persisted in chat history
        msgs = client.get(f"/api/chats/{chat_id}").json()["messages"]
        assert len(msgs) == 2
        assert msgs[1]["role"] == "assistant"


def test_sse_stream_emits_error_event_on_failure(tmp_path: Path) -> None:
    client, _ = _build_client(tmp_path, fail_stream=True)
    with client:
        chat_id = client.post("/api/chats", json={"title": "Stream Err"}).json()["id"]
        resp = client.post(
            f"/api/chats/{chat_id}/ask/stream",
            json={"question": "Explain Python GIL"},
        )
        assert resp.status_code == 200
        events = _parse_sse(resp.text)
        assert events[-1][0] == "error"
        assert "Unable to generate response" in events[-1][1]["message"]
