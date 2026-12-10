"""SHA-256 manifest tracking for incremental document ingestion."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ManifestDiff:
    """Result of comparing current docs/ files against manifest.json."""

    to_process: list[Path]
    unchanged: list[Path]
    deleted_sources: list[str]


def compute_sha256(path: Path) -> str:
    """Compute hex SHA-256 digest of a file in streaming chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def load_manifest(manifest_path: Path) -> dict[str, dict[str, Any]]:
    """Load manifest JSON mapping relative source_file -> metadata."""
    if not manifest_path.exists():
        return {}
    with manifest_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        return {}
    return data


def save_manifest(manifest_path: Path, manifest: dict[str, dict[str, Any]]) -> None:
    """Persist manifest JSON atomically via parent directory creation."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)


def diff_files(
    files: list[Path],
    base_dir: Path,
    manifest: dict[str, dict[str, Any]],
) -> ManifestDiff:
    """Classify files into new/modified, unchanged, and deleted since last ingest."""
    to_process: list[Path] = []
    unchanged: list[Path] = []
    seen_sources: set[str] = set()

    resolved_base = base_dir.resolve()
    for file_path in sorted(files):
        rel = file_path.resolve().relative_to(resolved_base).as_posix()
        seen_sources.add(rel)
        current_hash = compute_sha256(file_path)
        entry = manifest.get(rel)
        if entry is not None and entry.get("sha256") == current_hash:
            unchanged.append(file_path)
        else:
            to_process.append(file_path)

    deleted_sources = sorted(src for src in manifest if src not in seen_sources)
    return ManifestDiff(
        to_process=to_process,
        unchanged=unchanged,
        deleted_sources=deleted_sources,
    )
