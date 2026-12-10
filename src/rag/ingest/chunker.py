"""Structure-aware document and code chunker with contextual enrichment."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from rag.models import Chunk, RawDocument

_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_NUMBERED_ITEM_RE = re.compile(r"^\s*\d+[.)]\s+")
_CODE_BOUNDARY_RE = re.compile(
    r"^(?:async\s+def\s+|def\s+|class\s+|"
    r"(?:public|private|protected)?\s*(?:static\s+)?(?:class|interface|enum|record)\s+|"
    r"(?:export\s+)?(?:async\s+)?function\s+|"
    r"func\s+)"
)


def estimate_tokens(text: str) -> int:
    """Fast, deterministic token estimate (~1.3 tokens per whitespace word)."""
    words = len(text.split())
    if words == 0:
        return 0
    return max(1, int(round(words * 1.3)))


def _split_markdown_sections(text: str) -> list[tuple[str, str]]:
    """Split Markdown or plain text into (section_title, body) pairs by headings."""
    sections: list[tuple[str, str]] = []
    current_title = "Introduction"
    buffer: list[str] = []
    in_fence = False

    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            buffer.append(line)
            continue

        if not in_fence:
            match = _MD_HEADING_RE.match(line)
            if match:
                body = "\n".join(buffer).strip()
                if body:
                    sections.append((current_title, body))
                current_title = match.group(2).strip()
                buffer = [line]
                continue

        buffer.append(line)

    trailing = "\n".join(buffer).strip()
    if trailing:
        sections.append((current_title, trailing))

    return sections or [("Document", text.strip())]


def _split_code_sections(text: str) -> list[tuple[str, str]]:
    """Split source code by top-level class/function boundaries."""
    sections: list[tuple[str, str]] = []
    current_title = "Module Header"
    buffer: list[str] = []

    for line in text.splitlines():
        # Only split on unindented or single-indent top-level declarations
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if indent <= 4 and _CODE_BOUNDARY_RE.match(stripped):
            body = "\n".join(buffer).strip()
            if body:
                sections.append((current_title, body))
            sig = stripped.split("{", 1)[0].split(":", 1)[0].strip()
            current_title = sig[:80]
            buffer = [line]
        else:
            buffer.append(line)

    trailing = "\n".join(buffer).strip()
    if trailing:
        sections.append((current_title, trailing))

    return sections or [("Code", text.strip())]


def _split_atomic_blocks(text: str) -> list[str]:
    """Group lines into atomic blocks so tables, code fences, and lists stay intact."""
    blocks: list[str] = []
    lines = text.splitlines()
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # 1. Fenced code block
        if stripped.startswith("```"):
            fence_lines = [line]
            i += 1
            while i < n:
                fence_lines.append(lines[i])
                if lines[i].strip().startswith("```"):
                    i += 1
                    break
                i += 1
            blocks.append("\n".join(fence_lines))
            continue

        # 2. Markdown table block
        if stripped.startswith("|") and "|" in stripped[1:]:
            table_lines = [line]
            i += 1
            while i < n and lines[i].strip().startswith("|"):
                table_lines.append(lines[i])
                i += 1
            blocks.append("\n".join(table_lines))
            continue

        # 3. Numbered list block
        if _NUMBERED_ITEM_RE.match(line):
            list_lines = [line]
            i += 1
            while i < n and (
                _NUMBERED_ITEM_RE.match(lines[i])
                or (lines[i].startswith(("  ", "\t")) and lines[i].strip())
            ):
                list_lines.append(lines[i])
                i += 1
            blocks.append("\n".join(list_lines))
            continue

        # 4. Regular paragraph (until blank line or special block)
        para_lines = [line]
        i += 1
        while i < n:
            nxt = lines[i]
            nxt_s = nxt.strip()
            if (
                not nxt_s
                or nxt_s.startswith("```")
                or (nxt_s.startswith("|") and "|" in nxt_s[1:])
                or _NUMBERED_ITEM_RE.match(nxt)
            ):
                break
            para_lines.append(nxt)
            i += 1
        blocks.append("\n".join(para_lines))

    return blocks


def _pack_blocks_with_overlap(
    blocks: list[str],
    target_tokens: int,
    max_tokens: int,
    overlap_ratio: float,
) -> list[str]:
    """Pack atomic blocks into chunks near target_tokens with block/tail overlap."""
    if not blocks:
        return []

    chunks: list[str] = []
    current_blocks: list[str] = []
    current_tokens = 0
    overlap_budget = max(0, int(target_tokens * overlap_ratio))

    for block in blocks:
        block_tokens = estimate_tokens(block)

        # If adding this block stays within max_tokens, accumulate it
        if current_blocks and (current_tokens + block_tokens > max_tokens):
            chunks.append("\n\n".join(current_blocks))

            # Build overlap from trailing blocks of the emitted chunk
            overlap_blocks: list[str] = []
            overlap_tokens = 0
            for prev in reversed(current_blocks):
                pt = estimate_tokens(prev)
                if overlap_tokens + pt <= overlap_budget:
                    overlap_blocks.insert(0, prev)
                    overlap_tokens += pt
                else:
                    break

            current_blocks = overlap_blocks
            current_tokens = overlap_tokens

        # Handle an oversized single block (e.g., huge prose paragraph) by word slicing
        if block_tokens > max_tokens and not current_blocks:
            words = block.split()
            max_words = max(20, int(max_tokens / 1.3))
            step_words = max(10, int(max_words * (1.0 - overlap_ratio)))
            start = 0
            while start < len(words):
                end = min(len(words), start + max_words)
                chunks.append(" ".join(words[start:end]))
                if end >= len(words):
                    break
                start += step_words
            current_blocks = []
            current_tokens = 0
            continue

        current_blocks.append(block)
        current_tokens += block_tokens

    if current_blocks:
        chunks.append("\n\n".join(current_blocks))

    return chunks


def chunk_document(
    doc: RawDocument,
    *,
    target_tokens: int = 400,
    max_tokens: int = 500,
    overlap_ratio: float = 0.12,
    date_added: str | None = None,
    tags: tuple[str, ...] = (),
) -> list[Chunk]:
    """Split a RawDocument into structure-aware, context-enriched Chunks."""
    added = date_added or datetime.now(timezone.utc).date().isoformat()
    stem = Path(doc.source_file).stem.replace(" ", "_")
    is_code = doc.doc_type.startswith("code:")

    all_chunks: list[Chunk] = []
    chunk_counter = 0

    for page_num, page_text in doc.pages:
        if not page_text.strip():
            continue

        if is_code:
            sections = _split_code_sections(page_text)
        else:
            sections = _split_markdown_sections(page_text)

        for section_title, body in sections:
            blocks = _split_atomic_blocks(body)
            packed = _pack_blocks_with_overlap(
                blocks,
                target_tokens=target_tokens,
                max_tokens=max_tokens,
                overlap_ratio=overlap_ratio,
            )

            for passage in packed:
                if not passage.strip():
                    continue
                chunk_counter += 1
                page_tag = f"::p{page_num}" if page_num is not None else ""
                chunk_id = f"{stem}{page_tag}::c{chunk_counter}"

                header = f"[Document: {doc.source_file} | Section: {section_title}"
                if page_num is not None:
                    header += f" | Page: {page_num}"
                header += "]"

                enriched_text = f"{header}\n{passage}"
                all_chunks.append(
                    Chunk(
                        chunk_id=chunk_id,
                        text=enriched_text,
                        source_file=doc.source_file,
                        page=page_num,
                        section_title=section_title,
                        doc_type=doc.doc_type,
                        date_added=added,
                        tags=tags,
                    )
                )

    return all_chunks
