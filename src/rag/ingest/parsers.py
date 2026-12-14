"""Document and source-code parsers with PDF noise cleanup."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from rag.models import RawDocument

CODE_EXTENSIONS: dict[str, str] = {
    ".py": "code:python",
    ".java": "code:java",
    ".js": "code:javascript",
    ".ts": "code:typescript",
    ".tsx": "code:typescript",
    ".jsx": "code:javascript",
    ".go": "code:go",
    ".rs": "code:rust",
    ".c": "code:c",
    ".cpp": "code:cpp",
    ".h": "code:c",
    ".cs": "code:csharp",
    ".rb": "code:ruby",
    ".sql": "code:sql",
    ".sh": "code:shell",
    ".yaml": "code:yaml",
    ".yml": "code:yaml",
    ".json": "code:json",
    ".xml": "code:xml",
    ".html": "code:html",
}

IMAGE_EXTENSIONS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp"})

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {".pdf", ".md", ".markdown", ".txt", *CODE_EXTENSIONS.keys(), *IMAGE_EXTENSIONS}
)

_PAGE_NUM_RE = re.compile(
    r"^\s*(?:page\s+\d+(?:\s+of\s+\d+)?|[-–—]?\s*\d+\s*[-–—]?)\s*$",
    re.IGNORECASE,
)


def _fix_line_wraps(text: str) -> str:
    """Repair hyphenated word breaks and mid-sentence line wraps from PDFs."""
    # Rejoin words split across lines with a trailing hyphen: "docu-\nment" -> "document"
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    # Collapse single newlines that occur mid-sentence while preserving paragraph breaks
    lines = text.splitlines()
    merged: list[str] = []
    for line in lines:
        stripped = line.rstrip()
        if not stripped:
            merged.append("")
            continue
        if (
            merged
            and merged[-1]
            and not merged[-1].endswith((".", "!", "?", ":", ";"))
            and not stripped.startswith(("#", "-", "*", "•"))
            and not re.match(r"^\d+[.)]\s", stripped)
        ):
            merged[-1] = f"{merged[-1]} {stripped.lstrip()}"
        else:
            merged.append(stripped)
    return "\n".join(merged)


def _strip_repeated_headers_footers(pages_lines: list[list[str]]) -> list[list[str]]:
    """Remove top/bottom lines that repeat across most pages of a multi-page PDF."""
    if len(pages_lines) < 3:
        return pages_lines

    threshold = max(2, len(pages_lines) // 2 + 1)
    top_counts: Counter[str] = Counter()
    bottom_counts: Counter[str] = Counter()

    for lines in pages_lines:
        non_empty = [ln.strip() for ln in lines if ln.strip()]
        if not non_empty:
            continue
        top_counts[non_empty[0]] += 1
        if len(non_empty) > 1:
            bottom_counts[non_empty[-1]] += 1

    repeated_tops = {k for k, v in top_counts.items() if v >= threshold}
    repeated_bottoms = {k for k, v in bottom_counts.items() if v >= threshold}

    cleaned: list[list[str]] = []
    for lines in pages_lines:
        out: list[str] = []
        for ln in lines:
            s = ln.strip()
            if s in repeated_tops or s in repeated_bottoms or _PAGE_NUM_RE.match(s):
                continue
            out.append(ln)
        cleaned.append(out)
    return cleaned


class UnifiedParser:
    """Parses PDF, Markdown, plain text, and source code files into RawDocument."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self._base_dir = base_dir

    def _display_source(self, path: Path) -> str:
        if self._base_dir is not None:
            try:
                return path.resolve().relative_to(self._base_dir.resolve()).as_posix()
            except ValueError:
                pass
        return path.as_posix()

    def parse(self, path: Path) -> RawDocument:
        ext = path.suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported file extension: '{ext}' for {path}")

        source_file = self._display_source(path)

        if ext == ".pdf":
            return self._parse_pdf(path, source_file)
        if ext in IMAGE_EXTENSIONS:
            return self._parse_image(path, source_file)

        text = path.read_text(encoding="utf-8", errors="replace")
        if ext in (".md", ".markdown"):
            doc_type = "markdown"
        elif ext == ".txt":
            doc_type = "text"
        else:
            doc_type = CODE_EXTENSIONS[ext]

        return RawDocument(source_file=source_file, doc_type=doc_type, pages=[(None, text)])

    def _parse_pdf(self, path: Path, source_file: str) -> RawDocument:
        # Lazy import so non-PDF tests and core imports work without pymupdf loaded.
        import fitz  # type: ignore[import-untyped]

        raw_pages: list[list[str]] = []
        with fitz.open(path) as pdf:
            for page in pdf:
                raw_pages.append(page.get_text("text").splitlines())

        cleaned_pages = _strip_repeated_headers_footers(raw_pages)
        pages: list[tuple[int | None, str]] = []
        for idx, lines in enumerate(cleaned_pages, start=1):
            joined = _fix_line_wraps("\n".join(lines)).strip()
            if joined:
                pages.append((idx, joined))

        return RawDocument(source_file=source_file, doc_type="pdf", pages=pages)

    def _parse_image(self, path: Path, source_file: str) -> RawDocument:
        # Lazy import so non-OCR tests work without rapidocr-onnxruntime loaded.
        from rapidocr_onnxruntime import RapidOCR  # type: ignore[import-untyped]

        engine = RapidOCR()
        result, _ = engine(str(path))
        lines = [item[1].strip() for item in (result or []) if len(item) >= 2 and str(item[1]).strip()]
        text = "\n".join(lines).strip()
        pages = [(None, text)] if text else []
        return RawDocument(source_file=source_file, doc_type="image", pages=pages)
