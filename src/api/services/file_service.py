"""File upload, safe ZIP extraction, S3/local storage, and per-chat ingestion service."""

from __future__ import annotations

import hashlib
import mimetypes
import tempfile
from pathlib import Path

from api.dto.file_dto import ChatFileOut, FileUrlResponse, UploadResponse
from api.exceptions.handlers import BadRequestError, NotFoundError, PayloadTooLargeError
from api.repositories.chat_repository import ChatRepository
from api.repositories.file_repository import FileRepository
from api.services.chat_service import to_file_out
from api.utils.zip_utils import UnsafeZipError, extract_safe_zip_bytes
from rag.config import Settings
from rag.ingest.chunker import chunk_document
from rag.ingest.parsers import SUPPORTED_EXTENSIONS, UnifiedParser
from rag.interfaces import Embedder, FileStorage, KeywordIndex, SemanticCache, VectorStore


class FileService:
    """Handles per-chat file ingestion, presigned URL generation, and deletion."""

    def __init__(
        self,
        settings: Settings,
        chat_repo: ChatRepository,
        file_repo: FileRepository,
        storage: FileStorage,
        embedder: Embedder,
        vector_store: VectorStore,
        cache: SemanticCache | None = None,
        keyword_index: KeywordIndex | None = None,
    ) -> None:
        self._settings = settings
        self._chat_repo = chat_repo
        self._file_repo = file_repo
        self._storage = storage
        self._embedder = embedder
        self._vector_store = vector_store
        self._cache = cache
        self._keyword_index = keyword_index

    def _require_chat(self, chat_id: str) -> None:
        if self._chat_repo.get_by_id(chat_id) is None:
            raise NotFoundError("Chat not found.")

    def _ingest_bytes(
        self,
        *,
        chat_id: str,
        filename: str,
        data: bytes,
        content_type: str,
    ) -> ChatFileOut:
        suffix = Path(filename).suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            raise BadRequestError(f"Unsupported file type '{suffix}' for '{filename}'.")

        sha256 = hashlib.sha256(data).hexdigest()
        s3_key = self._storage.put_bytes(chat_id, filename, data, content_type=content_type)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir) / Path(filename).name
            tmp_path.write_bytes(data)
            parser = UnifiedParser(base_dir=Path(tmpdir))
            raw_doc = parser.parse(tmp_path)

        raw_doc = type(raw_doc)(
            source_file=filename,
            doc_type=raw_doc.doc_type,
            pages=raw_doc.pages,
        )
        chunks = chunk_document(
            raw_doc,
            target_tokens=self._settings.ingest.chunk_target_tokens,
            max_tokens=self._settings.ingest.chunk_max_tokens,
            overlap_ratio=self._settings.ingest.chunk_overlap_ratio,
            chat_id=chat_id,
        )

        if chunks:
            embeddings = self._embedder.embed_texts([c.text for c in chunks])
            self._vector_store.upsert(chunks, embeddings)
            if self._keyword_index is not None:
                self._keyword_index.upsert(chunks)

        if self._cache is not None:
            self._cache.clear()

        row = self._file_repo.add(
            chat_id=chat_id,
            filename=filename,
            s3_key=s3_key,
            storage_backend=self._settings.storage.backend,
            sha256=sha256,
            doc_type=raw_doc.doc_type,
            chunk_count=len(chunks),
        )
        return to_file_out(row)

    def upload_items(
        self,
        chat_id: str,
        items: list[tuple[str, bytes, str | None]],
    ) -> UploadResponse:
        self._require_chat(chat_id)
        max_bytes = self._settings.storage.max_upload_mb * 1024 * 1024
        uploaded_out: list[ChatFileOut] = []
        skipped: list[str] = []

        for raw_name, data, content_type in items:
            if len(data) > max_bytes:
                raise PayloadTooLargeError(
                    f"File '{raw_name}' exceeds max upload size ({self._settings.storage.max_upload_mb} MB)."
                )

            if Path(raw_name).suffix.lower() == ".zip":
                try:
                    entries = extract_safe_zip_bytes(
                        data,
                        max_total_bytes=max_bytes,
                        max_files=self._settings.storage.max_zip_files,
                    )
                except UnsafeZipError as exc:
                    raise BadRequestError(str(exc)) from exc

                for rel_name, content in entries:
                    ctype = mimetypes.guess_type(rel_name)[0] or "application/octet-stream"
                    uploaded_out.append(
                        self._ingest_bytes(
                            chat_id=chat_id,
                            filename=rel_name,
                            data=content,
                            content_type=ctype,
                        )
                    )
            else:
                if Path(raw_name).suffix.lower() not in SUPPORTED_EXTENSIONS:
                    skipped.append(raw_name)
                    continue
                ctype = content_type or mimetypes.guess_type(raw_name)[0] or "application/octet-stream"
                uploaded_out.append(
                    self._ingest_bytes(
                        chat_id=chat_id,
                        filename=raw_name,
                        data=data,
                        content_type=ctype,
                    )
                )

        return UploadResponse(files=uploaded_out, skipped=skipped)

    def ingest_text(self, chat_id: str, filename: str, content: str) -> ChatFileOut:
        self._require_chat(chat_id)
        clean_name = filename.strip()
        if not Path(clean_name).suffix:
            clean_name = f"{clean_name}.md"
        return self._ingest_bytes(
            chat_id=chat_id,
            filename=clean_name,
            data=content.encode("utf-8"),
            content_type="text/plain; charset=utf-8",
        )

    def delete_file(self, chat_id: str, file_id: str) -> None:
        row = self._file_repo.delete(chat_id, file_id)
        if row is None:
            raise NotFoundError("File not found.")
        self._storage.delete(row.s3_key)
        try:
            self._vector_store.delete_by_source(row.filename, chat_id=chat_id)  # type: ignore[call-arg]
        except TypeError:
            self._vector_store.delete_by_source(row.filename)
        if self._keyword_index is not None:
            self._keyword_index.delete_by_source(row.filename, chat_id=chat_id)
        if self._cache is not None:
            self._cache.clear()

    def get_file_url(self, chat_id: str, file_id: str) -> FileUrlResponse:
        row = self._file_repo.get_by_id(chat_id, file_id)
        if row is None:
            raise NotFoundError("File not found.")
        if row.storage_backend == "local":
            url = f"/api/chats/{chat_id}/files/{file_id}/download"
        else:
            url = self._storage.presign_get_url(
                row.s3_key, expires_in=self._settings.storage.presign_expiry_seconds
            )
        return FileUrlResponse(url=url, storage_backend=row.storage_backend)

    def get_file_bytes(self, chat_id: str, file_id: str) -> tuple[str, bytes, str]:
        row = self._file_repo.get_by_id(chat_id, file_id)
        if row is None:
            raise NotFoundError("File not found.")
        data = self._storage.get_bytes(row.s3_key)
        media_type = mimetypes.guess_type(row.filename)[0] or "application/octet-stream"
        return Path(row.filename).name, data, media_type
