"""Persistent BM25 keyword index using rank_bm25 with per-chat metadata filtering."""

from __future__ import annotations

import pickle
import re
from pathlib import Path
from typing import Any

from rank_bm25 import BM25Okapi

from rag.models import Chunk, RetrievedChunk

_TOKEN_RE = re.compile(r"[@a-z0-9_.-]+")


def tokenize_for_bm25(text: str) -> list[str]:
    """Tokenize text while preserving @annotations, error codes, and identifiers."""
    tokens: list[str] = []
    for raw in _TOKEN_RE.findall(text.lower()):
        cleaned = raw.strip(".-_")
        if cleaned:
            tokens.append(cleaned)
    return tokens


class BM25KeywordIndex:
    """Persistent BM25Okapi keyword index stored on disk via pickle."""

    def __init__(self, persist_path: Path = Path("store/bm25.pkl")) -> None:
        self._persist_path = persist_path
        self._chunks: dict[str, Chunk] = {}
        self._load()

    @staticmethod
    def _record_key(chunk: Chunk) -> str:
        return f"{chunk.chat_id or ''}:{chunk.chunk_id}"

    def _load(self) -> None:
        if not self._persist_path.exists():
            return
        with self._persist_path.open("rb") as fh:
            loaded = pickle.load(fh)
        if isinstance(loaded, dict):
            self._chunks = loaded

    def _save(self) -> None:
        self._persist_path.parent.mkdir(parents=True, exist_ok=True)
        with self._persist_path.open("wb") as fh:
            pickle.dump(self._chunks, fh)

    def upsert(self, chunks: list[Chunk]) -> None:
        if not chunks:
            return
        for chunk in chunks:
            self._chunks[self._record_key(chunk)] = chunk
        self._save()

    def delete_by_source(
        self, source_file: str, chat_id: str | None = None
    ) -> None:
        to_delete = [
            key
            for key, chunk in self._chunks.items()
            if chunk.source_file == source_file
            and (chat_id is None or chunk.chat_id == chat_id)
        ]
        if not to_delete:
            return
        for key in to_delete:
            del self._chunks[key]
        self._save()

    def delete_by_chat(self, chat_id: str) -> None:
        to_delete = [
            key for key, chunk in self._chunks.items() if chunk.chat_id == chat_id
        ]
        if not to_delete:
            return
        for key in to_delete:
            del self._chunks[key]
        self._save()

    def query(
        self,
        text: str,
        top_k: int,
        filters: dict[str, Any] | None = None,
    ) -> list[RetrievedChunk]:
        query_tokens = tokenize_for_bm25(text)
        if not query_tokens or not self._chunks:
            return []

        candidates: list[Chunk] = []
        for chunk in self._chunks.values():
            if filters and any(
                getattr(chunk, fk, None) != fv for fk, fv in filters.items()
            ):
                continue
            candidates.append(chunk)

        if not candidates:
            return []

        corpus_tokens = [tokenize_for_bm25(c.text) for c in candidates]
        bm25 = BM25Okapi(corpus_tokens)
        scores = bm25.get_scores(query_tokens)
        q_set = set(query_tokens)

        scored: list[RetrievedChunk] = []
        for chunk, c_tokens, raw_score in zip(
            candidates, corpus_tokens, scores, strict=True
        ):
            overlap = len(q_set.intersection(c_tokens))
            if overlap == 0:
                continue
            # When a chat has <=2 chunks, BM25Okapi IDF can be <= 0 even on exact matches;
            # fall back to lexical overlap ratio so small-corpus exact matches still surface.
            score = float(raw_score) if float(raw_score) > 0.0 else (overlap / len(q_set)) * 0.1
            scored.append(RetrievedChunk(chunk=chunk, score=score))

        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:top_k]
