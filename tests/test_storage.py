"""Offline tests for S3/local FileStorage, safe ZIP extraction, and image OCR."""

from __future__ import annotations

import io
import sys
import types
import zipfile
from pathlib import Path
from typing import Any

import pytest

from rag.adapters.storage_s3 import LocalFileStorage, S3FileStorage, build_object_key
from rag.ingest.parsers import UnifiedParser
from rag.ingest.zip_utils import UnsafeZipError, extract_safe_zip_bytes


class _FakeS3Body:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def read(self) -> bytes:
        return self._data


class _FakeBotoS3Client:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.calls: list[tuple[str, Any]] = []

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str) -> None:
        self.objects[(Bucket, Key)] = Body
        self.calls.append(("put_object", (Bucket, Key, ContentType)))

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        self.calls.append(("get_object", (Bucket, Key)))
        return {"Body": _FakeS3Body(self.objects[(Bucket, Key)])}

    def delete_object(self, *, Bucket: str, Key: str) -> None:
        self.objects.pop((Bucket, Key), None)
        self.calls.append(("delete_object", (Bucket, Key)))

    def generate_presigned_url(
        self, operation: str, *, Params: dict[str, str], ExpiresIn: int
    ) -> str:
        self.calls.append(("presign", (operation, Params, ExpiresIn)))
        return f"https://s3.example.com/{Params['Bucket']}/{Params['Key']}?expires={ExpiresIn}"


def test_s3_storage_scopes_keys_and_presigns() -> None:
    fake_client = _FakeBotoS3Client()
    storage = S3FileStorage(
        bucket="my-rag-bucket",
        prefix="rag-assistant",
        client=fake_client,
    )

    key = storage.put_bytes("chat-123", "../weird/notes.md", b"hello s3", "text/markdown")
    assert key == "rag-assistant/chat-123/notes.md"
    assert storage.get_bytes(key) == b"hello s3"

    url = storage.presign_get_url(key, expires_in=600)
    assert "my-rag-bucket/rag-assistant/chat-123/notes.md?expires=600" in url

    with pytest.raises(ValueError, match="outside prefix"):
        storage.delete("other-prefix/secret.txt")

    storage.delete(key)
    assert ("my-rag-bucket", key) not in fake_client.objects


def test_local_storage_roundtrip_and_traversal_guard(tmp_path: Path) -> None:
    storage = LocalFileStorage(base_dir=tmp_path / "uploads", prefix="rag")
    key = storage.put_bytes("c1", "hello.txt", b"local bytes")
    assert key == build_object_key("rag", "c1", "hello.txt")
    assert storage.get_bytes(key) == b"local bytes"
    assert storage.presign_get_url(key).startswith("file:")

    with pytest.raises(ValueError, match="Invalid storage key"):
        storage.get_bytes("../../outside.txt")

    storage.delete(key)
    assert not (tmp_path / "uploads" / key).exists()


def _make_zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
    return buf.getvalue()


def test_safe_zip_extracts_supported_and_skips_junk() -> None:
    raw_zip = _make_zip(
        {
            "src/app.py": b"def hi(): return 1",
            "docs/readme.md": b"# Hi",
            ".git/config": b"ignored",
            "node_modules/pkg/index.js": b"ignored",
            "__pycache__/mod.pyc": b"\x00\x01",
            "image.png": b"fake-png",
            "binary.exe": b"MZ",
        }
    )

    files = extract_safe_zip_bytes(raw_zip)
    names = [name for name, _ in files]
    assert names == ["src/app.py", "docs/readme.md", "image.png"]


def test_safe_zip_rejects_zip_slip_and_limits() -> None:
    evil_zip = _make_zip({"../../etc/passwd": b"root"})
    with pytest.raises(UnsafeZipError, match="Zip Slip"):
        extract_safe_zip_bytes(evil_zip)

    abs_zip = _make_zip({"/abs/path.txt": b"nope"})
    with pytest.raises(UnsafeZipError, match="absolute"):
        extract_safe_zip_bytes(abs_zip)

    big_zip = _make_zip({"a.txt": b"x" * 200})
    with pytest.raises(UnsafeZipError, match="exceeds limit"):
        extract_safe_zip_bytes(big_zip, max_total_bytes=100)


def test_image_parser_uses_rapidocr(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    img = tmp_path / "diagram.png"
    img.write_bytes(b"fake-image-bytes")

    class _FakeRapidOCR:
        def __call__(self, path: str):
            return ([[None, "Architecture", 0.99], [None, "FastAPI -> Chroma", 0.98]], None)

    fake_mod = types.SimpleNamespace(RapidOCR=_FakeRapidOCR)
    monkeypatch.setitem(sys.modules, "rapidocr_onnxruntime", fake_mod)

    parser = UnifiedParser(base_dir=tmp_path)
    doc = parser.parse(img)
    assert doc.doc_type == "image"
    assert doc.pages == [(None, "Architecture\nFastAPI -> Chroma")]
