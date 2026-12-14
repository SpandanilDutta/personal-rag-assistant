"""FastAPI route handlers for multi-chat RAG operations."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, Request, UploadFile, status
from fastapi.responses import Response

from api.db import ChatFileRow, ChatRow, MessageRow
from api.repository import ChatRepository
from api.schemas import (
    AskRequest,
    AskResponse,
    ChatCreateRequest,
    ChatDetailOut,
    ChatFileOut,
    ChatSummary,
    CitationOut,
    FileUrlResponse,
    MessageOut,
    TextIngestRequest,
    UploadResponse,
)
from rag.config import Settings
from rag.generation.answer import answer_question
from rag.ingest.chunker import chunk_document
from rag.ingest.parsers import SUPPORTED_EXTENSIONS, UnifiedParser
from rag.ingest.zip_utils import UnsafeZipError, extract_safe_zip_bytes
from rag.interfaces import Embedder, FileStorage, LLMClient, SemanticCache, VectorStore
from rag.retrieval.vector import VectorRetriever

router = APIRouter(prefix="/api")


def _to_chat_summary(row: ChatRow) -> ChatSummary:
    return ChatSummary(
        id=row.id,
        title=row.title,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _to_file_out(row: ChatFileRow) -> ChatFileOut:
    return ChatFileOut(
        id=row.id,
        chat_id=row.chat_id,
        filename=row.filename,
        s3_key=row.s3_key,
        storage_backend=row.storage_backend,
        sha256=row.sha256,
        doc_type=row.doc_type,
        chunk_count=row.chunk_count,
        created_at=row.created_at,
    )


def _to_message_out(row: MessageRow) -> MessageOut:
    raw_cits = json.loads(row.citations_json or "[]")
    citations = [
        CitationOut(**c) if isinstance(c, dict) else CitationOut(chunk_id=str(c))
        for c in raw_cits
    ]
    return MessageOut(
        id=row.id,
        chat_id=row.chat_id,
        role=row.role,
        content=row.content,
        pasted_code=row.pasted_code,
        citations=citations,
        intent=row.intent,
        provider_used=row.provider_used,
        created_at=row.created_at,
    )


def _ingest_bytes_for_chat(
    *,
    chat_id: str,
    filename: str,
    data: bytes,
    content_type: str,
    settings: Settings,
    repo: ChatRepository,
    storage: FileStorage,
    embedder: Embedder,
    vector_store: VectorStore,
    cache: SemanticCache | None,
) -> ChatFileOut:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{suffix}' for '{filename}'.",
        )

    sha256 = hashlib.sha256(data).hexdigest()
    s3_key = storage.put_bytes(chat_id, filename, data, content_type=content_type)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir) / Path(filename).name
        tmp_path.write_bytes(data)
        parser = UnifiedParser(base_dir=Path(tmpdir))
        raw_doc = parser.parse(tmp_path)

    # Preserve full relative name (e.g. from ZIP) as source_file
    raw_doc = type(raw_doc)(
        source_file=filename,
        doc_type=raw_doc.doc_type,
        pages=raw_doc.pages,
    )
    chunks = chunk_document(
        raw_doc,
        target_tokens=settings.ingest.chunk_target_tokens,
        max_tokens=settings.ingest.chunk_max_tokens,
        overlap_ratio=settings.ingest.chunk_overlap_ratio,
        chat_id=chat_id,
    )

    if chunks:
        embeddings = embedder.embed_texts([c.text for c in chunks])
        vector_store.upsert(chunks, embeddings)

    if cache is not None:
        cache.clear()

    row = repo.add_file(
        chat_id=chat_id,
        filename=filename,
        s3_key=s3_key,
        storage_backend=settings.storage.backend,
        sha256=sha256,
        doc_type=raw_doc.doc_type,
        chunk_count=len(chunks),
    )
    return _to_file_out(row)


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    settings: Settings = request.app.state.settings
    return {
        "status": "ok",
        "llm_provider": settings.llm.provider,
        "storage_backend": settings.storage.backend,
    }


@router.get("/chats", response_model=list[ChatSummary])
def list_chats(request: Request) -> list[ChatSummary]:
    repo: ChatRepository = request.app.state.repo
    return [_to_chat_summary(r) for r in repo.list_chats()]


@router.post("/chats", response_model=ChatSummary, status_code=status.HTTP_201_CREATED)
def create_chat(body: ChatCreateRequest, request: Request) -> ChatSummary:
    repo: ChatRepository = request.app.state.repo
    row = repo.create_chat(body.title)
    return _to_chat_summary(row)


@router.get("/chats/{chat_id}", response_model=ChatDetailOut)
def get_chat(chat_id: str, request: Request) -> ChatDetailOut:
    repo: ChatRepository = request.app.state.repo
    chat = repo.get_chat(chat_id)
    if chat is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")
    files = [_to_file_out(f) for f in repo.list_files(chat_id)]
    messages = [_to_message_out(m) for m in repo.list_messages(chat_id)]
    return ChatDetailOut(chat=_to_chat_summary(chat), files=files, messages=messages)


@router.delete("/chats/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chat(chat_id: str, request: Request) -> Response:
    repo: ChatRepository = request.app.state.repo
    storage: FileStorage = request.app.state.storage
    vector_store: VectorStore = request.app.state.vector_store
    cache: SemanticCache | None = request.app.state.cache

    chat = repo.get_chat(chat_id)
    if chat is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")

    files = repo.list_files(chat_id)
    for f in files:
        storage.delete(f.s3_key)

    delete_by_chat = getattr(vector_store, "delete_by_chat", None)
    if callable(delete_by_chat):
        delete_by_chat(chat_id)
    else:
        for f in files:
            vector_store.delete_by_source(f.filename)

    repo.delete_chat(chat_id)
    if cache is not None:
        cache.clear()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/chats/{chat_id}/upload", response_model=UploadResponse)
async def upload_files(
    chat_id: str,
    request: Request,
    files: list[UploadFile] = File(...),
) -> UploadResponse:
    repo: ChatRepository = request.app.state.repo
    if repo.get_chat(chat_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")

    settings: Settings = request.app.state.settings
    storage: FileStorage = request.app.state.storage
    embedder: Embedder = request.app.state.embedder
    vector_store: VectorStore = request.app.state.vector_store
    cache: SemanticCache | None = request.app.state.cache

    max_bytes = settings.storage.max_upload_mb * 1024 * 1024
    uploaded_out: list[ChatFileOut] = []
    skipped: list[str] = []

    for upload in files:
        raw_name = upload.filename or "upload.bin"
        data = await upload.read()
        if len(data) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File '{raw_name}' exceeds max upload size ({settings.storage.max_upload_mb} MB).",
            )

        if Path(raw_name).suffix.lower() == ".zip":
            try:
                entries = extract_safe_zip_bytes(
                    data,
                    max_total_bytes=max_bytes,
                    max_files=settings.storage.max_zip_files,
                )
            except UnsafeZipError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(exc),
                ) from exc

            for rel_name, content in entries:
                ctype = mimetypes.guess_type(rel_name)[0] or "application/octet-stream"
                uploaded_out.append(
                    _ingest_bytes_for_chat(
                        chat_id=chat_id,
                        filename=rel_name,
                        data=content,
                        content_type=ctype,
                        settings=settings,
                        repo=repo,
                        storage=storage,
                        embedder=embedder,
                        vector_store=vector_store,
                        cache=cache,
                    )
                )
        else:
            if Path(raw_name).suffix.lower() not in SUPPORTED_EXTENSIONS:
                skipped.append(raw_name)
                continue
            ctype = upload.content_type or mimetypes.guess_type(raw_name)[0] or "application/octet-stream"
            uploaded_out.append(
                _ingest_bytes_for_chat(
                    chat_id=chat_id,
                    filename=raw_name,
                    data=data,
                    content_type=ctype,
                    settings=settings,
                    repo=repo,
                    storage=storage,
                    embedder=embedder,
                    vector_store=vector_store,
                    cache=cache,
                )
            )

    return UploadResponse(files=uploaded_out, skipped=skipped)


@router.post("/chats/{chat_id}/ingest/text", response_model=ChatFileOut)
def ingest_text(chat_id: str, body: TextIngestRequest, request: Request) -> ChatFileOut:
    repo: ChatRepository = request.app.state.repo
    if repo.get_chat(chat_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")

    filename = body.filename.strip()
    if not Path(filename).suffix:
        filename = f"{filename}.md"

    return _ingest_bytes_for_chat(
        chat_id=chat_id,
        filename=filename,
        data=body.content.encode("utf-8"),
        content_type="text/plain; charset=utf-8",
        settings=request.app.state.settings,
        repo=repo,
        storage=request.app.state.storage,
        embedder=request.app.state.embedder,
        vector_store=request.app.state.vector_store,
        cache=request.app.state.cache,
    )


@router.delete("/chats/{chat_id}/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_file(chat_id: str, file_id: str, request: Request) -> Response:
    repo: ChatRepository = request.app.state.repo
    storage: FileStorage = request.app.state.storage
    vector_store: VectorStore = request.app.state.vector_store
    cache: SemanticCache | None = request.app.state.cache

    row = repo.delete_file(chat_id, file_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")

    storage.delete(row.s3_key)
    try:
        vector_store.delete_by_source(row.filename, chat_id=chat_id)  # type: ignore[call-arg]
    except TypeError:
        vector_store.delete_by_source(row.filename)

    if cache is not None:
        cache.clear()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/chats/{chat_id}/files/{file_id}/url", response_model=FileUrlResponse)
def get_file_url(chat_id: str, file_id: str, request: Request) -> FileUrlResponse:
    repo: ChatRepository = request.app.state.repo
    storage: FileStorage = request.app.state.storage
    settings: Settings = request.app.state.settings

    row = repo.get_file(chat_id, file_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")

    if row.storage_backend == "local":
        url = f"/api/chats/{chat_id}/files/{file_id}/download"
    else:
        url = storage.presign_get_url(
            row.s3_key, expires_in=settings.storage.presign_expiry_seconds
        )
    return FileUrlResponse(url=url, storage_backend=row.storage_backend)


@router.get("/chats/{chat_id}/files/{file_id}/download")
def download_local_file(chat_id: str, file_id: str, request: Request) -> Response:
    repo: ChatRepository = request.app.state.repo
    storage: FileStorage = request.app.state.storage
    row = repo.get_file(chat_id, file_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
    data = storage.get_bytes(row.s3_key)
    media_type = mimetypes.guess_type(row.filename)[0] or "application/octet-stream"
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{Path(row.filename).name}"'},
    )


@router.post("/chats/{chat_id}/ask", response_model=AskResponse)
def ask_in_chat(chat_id: str, body: AskRequest, request: Request) -> AskResponse:
    repo: ChatRepository = request.app.state.repo
    if repo.get_chat(chat_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")

    settings: Settings = request.app.state.settings
    embedder: Embedder = request.app.state.embedder
    vector_store: VectorStore = request.app.state.vector_store
    llm_client: LLMClient = request.app.state.llm_client
    cache: SemanticCache | None = request.app.state.cache

    repo.add_message(
        chat_id=chat_id,
        role="user",
        content=body.question,
        pasted_code=body.pasted_code,
    )

    retriever = VectorRetriever(embedder, vector_store, top_k=settings.retrieval.top_k)
    result = answer_question(
        body.question,
        retriever,
        llm_client,
        settings,
        pasted_code=body.pasted_code,
        filters={"chat_id": chat_id},
        cache=cache,
        corpus_version=f"chat:{chat_id}",
    )

    citations_payload = (
        result.citation_details
        if result.citation_details
        else [{"chunk_id": cid} for cid in result.citations]
    )

    msg_row = repo.add_message(
        chat_id=chat_id,
        role="assistant",
        content=result.answer,
        citations=citations_payload,
        intent=result.intent.value,
        provider_used=result.provider_used,
    )

    return AskResponse(
        answer=result.answer,
        found=result.found,
        intent=result.intent.value,
        provider_used=result.provider_used,
        cache_hit=result.cache_hit,
        citations=[CitationOut(**c) for c in citations_payload],
        invalid_citations=result.invalid_citations,
        message_id=msg_row.id,
    )
