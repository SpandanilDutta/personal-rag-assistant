"""Object storage adapters: S3/MinIO/R2 (boto3) and local disk fallback."""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath
from typing import Any

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    """Normalize an uploaded filename to a safe single-segment name."""
    name = PurePosixPath(filename.replace("\\", "/")).name
    cleaned = _SAFE_NAME_RE.sub("_", name).strip("._")
    return cleaned or "file.bin"


def build_object_key(prefix: str, chat_id: str, filename: str) -> str:
    """Build a prefix-scoped key: <prefix>/<chat_id>/<safe_filename>."""
    safe_chat = _SAFE_NAME_RE.sub("_", chat_id).strip("._") or "default"
    safe_file = sanitize_filename(filename)
    clean_prefix = prefix.strip("/")
    if clean_prefix:
        return f"{clean_prefix}/{safe_chat}/{safe_file}"
    return f"{safe_chat}/{safe_file}"


class S3FileStorage:
    """S3-compatible FileStorage adapter (AWS S3, MinIO, or Cloudflare R2)."""

    def __init__(
        self,
        bucket: str,
        *,
        prefix: str = "rag-assistant",
        region: str = "us-east-1",
        endpoint_url: str = "",
        aws_access_key_id: str = "",
        aws_secret_access_key: str = "",
        client: Any | None = None,
    ) -> None:
        if not bucket:
            raise ValueError("S3_BUCKET is required when storage.backend is 's3'.")
        self._bucket = bucket
        self._prefix = prefix.strip("/")

        if client is not None:
            self._client = client
        else:
            import boto3  # type: ignore[import-untyped]

            kwargs: dict[str, Any] = {"region_name": region}
            if endpoint_url:
                kwargs["endpoint_url"] = endpoint_url
            if aws_access_key_id and aws_secret_access_key:
                kwargs["aws_access_key_id"] = aws_access_key_id
                kwargs["aws_secret_access_key"] = aws_secret_access_key
            self._client = boto3.client("s3", **kwargs)

    def _assert_scoped(self, key: str) -> None:
        if self._prefix and not key.startswith(f"{self._prefix}/"):
            raise ValueError(f"Refusing to access key outside prefix '{self._prefix}': {key}")

    def put_bytes(
        self,
        chat_id: str,
        filename: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        key = build_object_key(self._prefix, chat_id, filename)
        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return key

    def get_bytes(self, key: str) -> bytes:
        self._assert_scoped(key)
        resp = self._client.get_object(Bucket=self._bucket, Key=key)
        return bytes(resp["Body"].read())

    def delete(self, key: str) -> None:
        self._assert_scoped(key)
        self._client.delete_object(Bucket=self._bucket, Key=key)

    def presign_get_url(self, key: str, expires_in: int = 900) -> str:
        self._assert_scoped(key)
        return str(
            self._client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": key},
                ExpiresIn=expires_in,
            )
        )


class LocalFileStorage:
    """Local disk FileStorage fallback for offline development and tests."""

    def __init__(self, base_dir: Path, prefix: str = "rag-assistant") -> None:
        self._base_dir = base_dir.resolve()
        self._base_dir.mkdir(parents=True, exist_ok=True)
        self._prefix = prefix.strip("/")

    def _resolve_key(self, key: str) -> Path:
        target = (self._base_dir / key).resolve()
        if self._base_dir not in target.parents and target != self._base_dir:
            raise ValueError(f"Invalid storage key path: {key}")
        return target

    def put_bytes(
        self,
        chat_id: str,
        filename: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        key = build_object_key(self._prefix, chat_id, filename)
        target = self._resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key

    def get_bytes(self, key: str) -> bytes:
        target = self._resolve_key(key)
        return target.read_bytes()

    def delete(self, key: str) -> None:
        target = self._resolve_key(key)
        if target.exists():
            target.unlink()

    def presign_get_url(self, key: str, expires_in: int = 900) -> str:
        target = self._resolve_key(key)
        return target.as_uri()
