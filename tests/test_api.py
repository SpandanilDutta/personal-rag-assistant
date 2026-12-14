"""Offline FastAPI backend tests using TestClient, in-memory SQLite, and fake adapters."""

from __future__ import annotations

import io
import zipfile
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
    RetrievalSettings,
    SemanticCacheSettings,
    Settings,
    StorageSettings,
    VectorStoreSettings,
)
from rag.models import Chunk, RetrievedChunk


class _FakeEmbedder:
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        lower = text.lower()
        return [
            1.0 if "alpha" in lower or "fastapi" in lower else 0.0,
            1.0 if "beta" in lower else 0.0,
        ]


class _FakeVectorStore:
    def __init__(self) -> None:
        self._items: dict[str, tuple[Chunk, list[float]]] = {}

    def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        for c, emb in zip(chunks, embeddings, strict=True):
            key = f"{c.chat_id or ''}:{c.chunk_id}"
            self._items[key] = (c, emb)

    def delete_by_source(self, source_file: str, chat_id: str | None = None) -> None:
        for k in [
            k
            for k, (c, _) in self._items.items()
            if c.source_file == source_file and (chat_id is None or c.chat_id == chat_id)
        ]:
            del self._items[k]

    def delete_by_chat(self, chat_id: str) -> None:
        for k in [k for k, (c, _) in self._items.items() if c.chat_id == chat_id]:
            del self._items[k]

    def query(
        self,
        embedding: list[float],
        top_k: int,
        filters: dict[str, Any] | None = None,
    ) -> list[RetrievedChunk]:
        scored: list[RetrievedChunk] = []
        for c, emb in self._items.values():
            if filters and any(getattr(c, fk, None) != fv for fk, fv in filters.items()):
                continue
            dot = sum(a * b for a, b in zip(embedding, emb, strict=True))
            na = sum(a * a for a in embedding) ** 0.5
            nb = sum(b * b for b in emb) ** 0.5
            score = (dot / (na * nb)) if na and nb else 0.0
            scored.append(RetrievedChunk(chunk=c, score=score))
        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:top_k]


class _FakeLLMClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append((system_prompt, user_prompt))
        if "[alpha::c1]" in user_prompt:
            return "Alpha uses FastAPI [alpha::c1]."
        return "I could not find this in your documents."


def _build_test_client(tmp_path: Path) -> tuple[TestClient, _FakeVectorStore, LocalFileStorage]:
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

    app = create_app(
        settings=settings,
        engine=engine,
        embedder=_FakeEmbedder(),
        vector_store=store,
        storage=storage,
        cache=None,
        llm_client=_FakeLLMClient(),
        frontend_dist_dir=None,
    )
    return TestClient(app), store, storage


def test_multi_chat_isolation_upload_ask_and_cascade_delete(tmp_path: Path) -> None:
    client, store, _storage = _build_test_client(tmp_path)

    with client:
        assert client.get("/api/health").status_code == 200

        chat_a = client.post("/api/chats", json={"title": "Chat A"}).json()["id"]
        chat_b = client.post("/api/chats", json={"title": "Chat B"}).json()["id"]

        # Upload alpha.md ONLY to Chat A
        up = client.post(
            f"/api/chats/{chat_a}/upload",
            files=[("files", ("alpha.md", b"# Alpha\nAlpha uses FastAPI.", "text/markdown"))],
        )
        assert up.status_code == 200
        uploaded_file = up.json()["files"][0]
        assert uploaded_file["filename"] == "alpha.md"

        # Chat A sees the file; Chat B does not
        detail_a = client.get(f"/api/chats/{chat_a}").json()
        detail_b = client.get(f"/api/chats/{chat_b}").json()
        assert len(detail_a["files"]) == 1
        assert len(detail_b["files"]) == 0

        # Ask in Chat A -> grounded hit with citation
        ask_a = client.post(
            f"/api/chats/{chat_a}/ask",
            json={"question": "What does Alpha use?"},
        )
        assert ask_a.status_code == 200
        body_a = ask_a.json()
        assert body_a["found"] is True
        assert body_a["citations"][0]["chunk_id"] == "alpha::c1"

        # Ask same question in Chat B -> isolated! Cannot see Chat A's file
        ask_b = client.post(
            f"/api/chats/{chat_b}/ask",
            json={"question": "What does Alpha use?"},
        )
        assert ask_b.status_code == 200
        body_b = ask_b.json()
        assert body_b["intent"] != "document_grounded"
        assert body_b["citations"] == []
        assert "alpha::c1" not in body_b["answer"]

        # Presigned/local URL + download works for Chat A's file
        url_res = client.get(f"/api/chats/{chat_a}/files/{uploaded_file['id']}/url")
        assert url_res.status_code == 200
        dl_res = client.get(url_res.json()["url"])
        assert dl_res.status_code == 200
        assert b"Alpha uses FastAPI." in dl_res.content

        # Delete Chat A -> cascades DB rows and clears vectors
        del_res = client.delete(f"/api/chats/{chat_a}")
        assert del_res.status_code == 204
        assert client.get(f"/api/chats/{chat_a}").status_code == 404
        assert store._items == {}


def test_paste_text_zip_upload_and_zip_slip_rejection(tmp_path: Path) -> None:
    client, _store, _storage = _build_test_client(tmp_path)

    with client:
        chat_id = client.post("/api/chats", json={"title": "Code Chat"}).json()["id"]

        # Pasted text ingest
        txt_res = client.post(
            f"/api/chats/{chat_id}/ingest/text",
            json={"filename": "notes.md", "content": "# Notes\nFastAPI note."},
        )
        assert txt_res.status_code == 200
        file_id = txt_res.json()["id"]

        # Delete single file
        assert client.delete(f"/api/chats/{chat_id}/files/{file_id}").status_code == 204
        assert client.get(f"/api/chats/{chat_id}").json()["files"] == []

        # Valid ZIP upload
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("src/service.py", "def run():\n    return 1\n")
            zf.writestr("node_modules/ignore.js", "ignored")
        zip_res = client.post(
            f"/api/chats/{chat_id}/upload",
            files=[("files", ("repo.zip", buf.getvalue(), "application/zip"))],
        )
        assert zip_res.status_code == 200
        assert [f["filename"] for f in zip_res.json()["files"]] == ["src/service.py"]

        # Zip Slip rejection
        evil_buf = io.BytesIO()
        with zipfile.ZipFile(evil_buf, "w") as zf:
            zf.writestr("../../evil.py", "bad")
        bad_res = client.post(
            f"/api/chats/{chat_id}/upload",
            files=[("files", ("evil.zip", evil_buf.getvalue(), "application/zip"))],
        )
        assert bad_res.status_code == 400
