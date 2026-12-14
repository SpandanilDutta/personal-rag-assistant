"""Safe ZIP archive extraction with Zip Slip, size, count, and junk-dir guards."""

from __future__ import annotations

import io
import zipfile
from pathlib import PurePosixPath

from rag.ingest.parsers import SUPPORTED_EXTENSIONS

IGNORED_DIRS: frozenset[str] = frozenset(
    {".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", "dist", "build"}
)


class UnsafeZipError(ValueError):
    """Raised when a ZIP archive violates Zip Slip, size, or file-count limits."""


def extract_safe_zip_bytes(
    data: bytes,
    *,
    max_total_bytes: int = 25 * 1024 * 1024,
    max_files: int = 100,
) -> list[tuple[str, bytes]]:
    """Safely extract supported non-junk files from an in-memory ZIP archive."""
    extracted: list[tuple[str, bytes]] = []
    total_uncompressed = 0

    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        members = zf.infolist()
        if len(members) > max_files * 3:
            raise UnsafeZipError(f"ZIP archive contains too many entries ({len(members)}).")

        for info in members:
            if info.is_dir():
                continue

            norm_name = info.filename.replace("\\", "/")
            pure = PurePosixPath(norm_name)

            # Zip Slip guard: reject absolute paths, drive letters, or parent traversal
            if norm_name.startswith("/") or pure.is_absolute() or ":" in pure.parts[0]:
                raise UnsafeZipError(f"Unsafe absolute path in ZIP: {info.filename}")
            if ".." in pure.parts:
                raise UnsafeZipError(f"Zip Slip path traversal detected: {info.filename}")

            # Skip junk directories
            if any(part in IGNORED_DIRS for part in pure.parts[:-1]):
                continue

            # Only extract supported document/code/image extensions
            if pure.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue

            total_uncompressed += info.file_size
            if total_uncompressed > max_total_bytes:
                raise UnsafeZipError(
                    f"ZIP uncompressed size exceeds limit ({max_total_bytes} bytes)."
                )

            if len(extracted) >= max_files:
                raise UnsafeZipError(f"ZIP exceeds maximum supported file count ({max_files}).")

            extracted.append((pure.as_posix(), zf.read(info)))

    return extracted
