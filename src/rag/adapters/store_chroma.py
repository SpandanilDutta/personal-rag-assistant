"""Persistent Chroma VectorStore adapter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import chromadb

from rag.models import Chunk, RetrievedChunk


class ChromaVectorStore:
    """Local persistent Chroma vector store using cosine similarity."""

    def __init__(self, persist_dir: Path, collection_name: str = "personal_rag") -> None:
        persist_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(persist_dir))
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        if not chunks:
            return
        ids = [c.chunk_id for c in chunks]
        documents = [c.text for c in chunks]
        metadatas = []
        for c in chunks:
            meta: dict[str, Any] = {
                "source_file": c.source_file,
                "page": c.page if c.page is not None else -1,
                "section_title": c.section_title,
                "doc_type": c.doc_type,
                "date_added": c.date_added,
                "tags": ",".join(c.tags),
            }
            if c.chat_id is not None:
                meta["chat_id"] = c.chat_id
            metadatas.append(meta)
        self._collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )

    def delete_by_source(self, source_file: str, chat_id: str | None = None) -> None:
        if chat_id is not None:
            self._collection.delete(
                where={"$and": [{"source_file": source_file}, {"chat_id": chat_id}]}
            )
        else:
            self._collection.delete(where={"source_file": source_file})

    def delete_by_chat(self, chat_id: str) -> None:
        self._collection.delete(where={"chat_id": chat_id})

    def query(
        self,
        embedding: list[float],
        top_k: int,
        filters: dict[str, Any] | None = None,
    ) -> list[RetrievedChunk]:
        count = self._collection.count()
        if count == 0:
            return []

        kwargs: dict[str, Any] = {
            "query_embeddings": [embedding],
            "n_results": min(top_k, count),
            "include": ["documents", "metadatas", "distances"],
        }
        if filters:
            kwargs["where"] = filters

        res = self._collection.query(**kwargs)
        ids = res.get("ids", [[]])[0]
        docs = res.get("documents", [[]])[0]
        metas = res.get("metadatas", [[]])[0]
        dists = res.get("distances", [[]])[0]

        results: list[RetrievedChunk] = []
        for cid, doc_text, meta, dist in zip(ids, docs, metas, dists, strict=True):
            raw_page = meta.get("page", -1)
            page = int(raw_page) if isinstance(raw_page, int) and raw_page >= 0 else None
            raw_tags = str(meta.get("tags", ""))
            tags = tuple(t for t in raw_tags.split(",") if t)

            chunk = Chunk(
                chunk_id=str(cid),
                text=str(doc_text),
                source_file=str(meta.get("source_file", "")),
                page=page,
                section_title=str(meta.get("section_title", "")),
                doc_type=str(meta.get("doc_type", "")),
                date_added=str(meta.get("date_added", "")),
                tags=tags,
                chat_id=str(meta["chat_id"]) if meta.get("chat_id") is not None else None,
            )
            similarity = max(0.0, min(1.0, 1.0 - float(dist)))
            results.append(RetrievedChunk(chunk=chunk, score=similarity))

        return results
