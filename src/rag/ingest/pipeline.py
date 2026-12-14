"""End-to-end ingestion orchestrator: scan -> diff -> parse -> chunk -> embed -> store."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from rag.config import Settings
from rag.ingest.chunker import chunk_document
from rag.ingest.manifest import compute_sha256, diff_files, load_manifest, save_manifest
from rag.ingest.parsers import SUPPORTED_EXTENSIONS, UnifiedParser
from rag.interfaces import Embedder, KeywordIndex, Parser, SemanticCache, VectorStore


@dataclass(frozen=True)
class IngestSummary:
    """Summary of an incremental ingestion run."""

    processed_files: int
    skipped_files: int
    deleted_files: int
    chunks_upserted: int
    errors: list[str] = field(default_factory=list)


def scan_supported_files(docs_dir: Path) -> list[Path]:
    """Recursively collect supported files under docs_dir."""
    if not docs_dir.exists():
        return []
    return sorted(
        p
        for p in docs_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def get_corpus_version(manifest_path: Path) -> str:
    """Return a deterministic version string for the current ingested corpus."""
    if not manifest_path.exists():
        return "empty"
    return compute_sha256(manifest_path)


def run_ingest(
    settings: Settings,
    embedder: Embedder,
    vector_store: VectorStore,
    parser: Parser | None = None,
    semantic_cache: SemanticCache | None = None,
    keyword_index: KeywordIndex | None = None,
) -> IngestSummary:
    """Incrementally ingest documents and code from settings.ingest.docs_dir."""
    docs_dir = settings.ingest.docs_dir
    docs_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = settings.ingest.manifest_path

    active_parser = parser or UnifiedParser(base_dir=docs_dir)
    manifest = load_manifest(manifest_path)
    files = scan_supported_files(docs_dir)
    diff = diff_files(files, docs_dir, manifest)

    deleted_count = 0
    for source_file in diff.deleted_sources:
        vector_store.delete_by_source(source_file)
        if keyword_index is not None:
            keyword_index.delete_by_source(source_file)
        manifest.pop(source_file, None)
        deleted_count += 1

    processed_count = 0
    total_chunks = 0
    errors: list[str] = []
    resolved_base = docs_dir.resolve()

    for file_path in diff.to_process:
        rel_source = file_path.resolve().relative_to(resolved_base).as_posix()
        try:
            raw_doc = active_parser.parse(file_path)
            chunks = chunk_document(
                raw_doc,
                target_tokens=settings.ingest.chunk_target_tokens,
                max_tokens=settings.ingest.chunk_max_tokens,
                overlap_ratio=settings.ingest.chunk_overlap_ratio,
            )

            # Remove stale chunks for modified files before upserting new ones
            if rel_source in manifest:
                vector_store.delete_by_source(rel_source)
                if keyword_index is not None:
                    keyword_index.delete_by_source(rel_source)

            if chunks:
                texts = [c.text for c in chunks]
                embeddings = embedder.embed_texts(texts)
                vector_store.upsert(chunks, embeddings)
                if keyword_index is not None:
                    keyword_index.upsert(chunks)
                total_chunks += len(chunks)

            manifest[rel_source] = {
                "sha256": compute_sha256(file_path),
                "mtime": file_path.stat().st_mtime,
                "chunk_ids": [c.chunk_id for c in chunks],
            }
            processed_count += 1
        except Exception as exc:  # noqa: BLE001 - report per-file failure without aborting batch
            errors.append(f"{rel_source}: {exc}")

    save_manifest(manifest_path, manifest)

    if semantic_cache is not None and (processed_count > 0 or deleted_count > 0):
        semantic_cache.clear()

    return IngestSummary(
        processed_files=processed_count,
        skipped_files=len(diff.unchanged),
        deleted_files=deleted_count,
        chunks_upserted=total_chunks,
        errors=errors,
    )
