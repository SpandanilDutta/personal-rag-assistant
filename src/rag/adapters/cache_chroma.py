"""Persistent Chroma-backed SemanticCache adapter."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

import chromadb

from rag.models import AnswerResult, IntentType


class ChromaSemanticCache:
    """Stores and retrieves semantically similar answers in a Chroma collection."""

    def __init__(
        self,
        persist_dir: Path,
        collection_name: str = "semantic_cache",
        ttl_seconds: int | None = 86400,
    ) -> None:
        persist_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(persist_dir))
        self._collection_name = collection_name
        self._ttl_seconds = ttl_seconds
        self._collection = self._get_or_create_collection()

    def _get_or_create_collection(self) -> Any:
        return self._client.get_or_create_collection(
            name=self._collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def lookup(
        self,
        query_embedding: list[float],
        *,
        threshold: float,
        context_key: str,
    ) -> AnswerResult | None:
        if self._collection.count() == 0:
            return None

        res = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=1,
            where={"context_key": context_key},
            include=["metadatas", "distances"],
        )
        ids = res.get("ids", [[]])[0]
        metas = res.get("metadatas", [[]])[0]
        dists = res.get("distances", [[]])[0]
        if not ids:
            return None

        entry_id = str(ids[0])
        meta = metas[0]
        dist = float(dists[0])
        similarity = max(0.0, min(1.0, 1.0 - dist))
        if similarity < threshold:
            return None

        created_at = float(meta.get("created_at", 0.0))
        if self._ttl_seconds is not None and (time.time() - created_at) > self._ttl_seconds:
            self._collection.delete(ids=[entry_id])
            return None

        payload = json.loads(str(meta["result_json"]))
        return AnswerResult(
            answer=str(payload["answer"]),
            citations=list(payload.get("citations", [])),
            found=bool(payload.get("found", True)),
            intent=IntentType(str(payload.get("intent", IntentType.DOCUMENT_GROUNDED.value))),
            invalid_citations=list(payload.get("invalid_citations", [])),
            provider_used=str(payload.get("provider_used", "")),
            cache_hit=True,
            citation_details=list(payload.get("citation_details", [])),
        )

    def store(
        self,
        question: str,
        query_embedding: list[float],
        result: AnswerResult,
        *,
        context_key: str,
    ) -> None:
        payload = {
            "answer": result.answer,
            "citations": result.citations,
            "found": result.found,
            "intent": result.intent.value,
            "invalid_citations": result.invalid_citations,
            "provider_used": result.provider_used,
            "citation_details": result.citation_details,
        }
        entry_id = str(uuid.uuid4())
        self._collection.upsert(
            ids=[entry_id],
            documents=[question],
            embeddings=[query_embedding],
            metadatas=[
                {
                    "context_key": context_key,
                    "created_at": time.time(),
                    "result_json": json.dumps(payload),
                }
            ],
        )

    def clear(self) -> None:
        try:
            self._client.delete_collection(name=self._collection_name)
        except Exception:  # noqa: BLE001 - collection may not exist yet
            pass
        self._collection = self._get_or_create_collection()
