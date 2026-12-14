"""Thin HTTP controller for file upload, text ingest, presigned URLs, and deletion."""

from __future__ import annotations

from fastapi import APIRouter, File, Request, UploadFile, status
from fastapi.responses import Response

from api.dto.file_dto import ChatFileOut, FileUrlResponse, TextIngestRequest, UploadResponse

router = APIRouter(prefix="/api/chats/{chat_id}", tags=["files"])


@router.post("/upload", response_model=UploadResponse)
async def upload_files(
    chat_id: str,
    request: Request,
    files: list[UploadFile] = File(...),
) -> UploadResponse:
    items = [(f.filename or "upload.bin", await f.read(), f.content_type) for f in files]
    return request.app.state.container.file_service.upload_items(chat_id, items)


@router.post("/ingest/text", response_model=ChatFileOut)
def ingest_text(chat_id: str, body: TextIngestRequest, request: Request) -> ChatFileOut:
    return request.app.state.container.file_service.ingest_text(
        chat_id, body.filename, body.content
    )


@router.delete("/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_file(chat_id: str, file_id: str, request: Request) -> Response:
    request.app.state.container.file_service.delete_file(chat_id, file_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/files/{file_id}/url", response_model=FileUrlResponse)
def get_file_url(chat_id: str, file_id: str, request: Request) -> FileUrlResponse:
    return request.app.state.container.file_service.get_file_url(chat_id, file_id)


@router.get("/files/{file_id}/download")
def download_local_file(chat_id: str, file_id: str, request: Request) -> Response:
    filename, data, media_type = request.app.state.container.file_service.get_file_bytes(
        chat_id, file_id
    )
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )
