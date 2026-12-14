"""Structure-aware document and code chunker with BGE tokenization and contextual enrichment."""

from __future__ import annotations

import ast
import re
from collections.abc import Callable
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from rag.models import Chunk, RawDocument

BGE_MODEL_NAME = "BAAI/bge-small-en-v1.5"
BGE_MAX_TOKENS = 512

_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_NUMBERED_ITEM_RE = re.compile(r"^\s*\d+[.)]\s+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_CODE_BOUNDARY_RE = re.compile(
    r"^(?:async\s+def\s+|def\s+|class\s+|"
    r"(?:public|private|protected)?\s*(?:static\s+)?(?:final\s+|abstract\s+)?"
    r"(?:class|interface|enum|record)\s+|"
    r"(?:export\s+)?(?:async\s+)?function\s+|"
    r"func\s+)"
)
_JAVA_CLASS_RE = re.compile(
    r"^\s*(?:(?:public|private|protected|abstract|final|static)\s+)*"
    r"(?:class|interface|enum|record)\s+([A-Za-z_]\w*)"
)
_JAVA_METHOD_RE = re.compile(
    r"^\s*(?:(?:public|private|protected|static|final|synchronized|abstract|default|native)\s+)+"
    r"(?:<[^>]+>\s+)?[\w<>\[\], ?]+\s+([A-Za-z_]\w*)\s*\("
)


def estimate_tokens(text: str) -> int:
    """Fast, deterministic fallback token estimate (~1.3 tokens per whitespace word)."""
    words = len(text.split())
    if words == 0:
        return 0
    return max(1, int(round(words * 1.3)))


@lru_cache(maxsize=1)
def _get_bge_tokenizer() -> Any | None:
    """Lazily load and cache the BGE tokenizer; return None if unavailable offline."""
    try:
        from transformers import AutoTokenizer  # type: ignore[import-untyped]

        return AutoTokenizer.from_pretrained(BGE_MODEL_NAME, local_files_only=False)
    except Exception:  # noqa: BLE001 - safe offline fallback
        return None


def count_tokens(
    text: str,
    token_counter: Callable[[str], int] | None = None,
) -> int:
    """Count tokens using injected counter, cached BGE tokenizer, or fallback estimator."""
    if not text:
        return 0
    if token_counter is not None:
        return token_counter(text)
    tokenizer = _get_bge_tokenizer()
    if tokenizer is not None:
        return len(tokenizer.encode(text, add_special_tokens=True))
    return estimate_tokens(text)


def _split_markdown_sections(text: str) -> list[tuple[str, str]]:
    """Split Markdown or PDF text into (section_title, body) pairs by headings."""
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
    """Fallback regex splitter for generic code or Python files with syntax errors."""
    sections: list[tuple[str, str]] = []
    current_title = "Module Header"
    buffer: list[str] = []

    for line in text.splitlines():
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


def _node_start_line(node: ast.AST) -> int:
    decorators = getattr(node, "decorator_list", None) or []
    if decorators:
        return min(d.lineno for d in decorators)
    return node.lineno  # type: ignore[attr-defined]


def _slice_lines(lines: list[str], start_1based: int, end_1based: int) -> str:
    return "\n".join(lines[start_1based - 1 : end_1based]).strip()


def _split_python_ast(
    text: str,
    max_body_tokens: int,
    count_fn: Callable[[str], int],
) -> list[tuple[str, str]]:
    """Extract Python classes, methods, and functions via AST with parent class context."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return _split_code_sections(text)

    lines = text.splitlines()
    if not tree.body:
        return [("Module", text.strip())] if text.strip() else []

    sections: list[tuple[str, str]] = []
    header_buffer: list[str] = []
    cursor = 1

    def _flush_header(up_to_line: int) -> None:
        nonlocal cursor
        if cursor <= up_to_line:
            snippet = _slice_lines(lines, cursor, up_to_line)
            if snippet:
                header_buffer.append(snippet)
            cursor = up_to_line + 1

    def _emit_buffered_header() -> None:
        if header_buffer:
            joined = "\n".join(header_buffer).strip()
            if joined:
                sections.append(("Module Header", joined))
            header_buffer.clear()

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            start = _node_start_line(node)
            end = node.end_lineno or start
            _flush_header(start - 1)
            _emit_buffered_header()

            node_code = _slice_lines(lines, start, end)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
                sections.append((f"{prefix} {node.name}", node_code))
            else:
                # ClassDef: keep whole class if it fits; otherwise split by methods with class header
                if count_fn(node_code) <= max_body_tokens:
                    sections.append((f"class {node.name}", node_code))
                else:
                    methods = [
                        m
                        for m in node.body
                        if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
                    ]
                    if not methods:
                        sections.append((f"class {node.name}", node_code))
                    else:
                        first_m_start = _node_start_line(methods[0])
                        class_header = _slice_lines(lines, start, first_m_start - 1)
                        for m in methods:
                            m_start = _node_start_line(m)
                            m_end = m.end_lineno or m_start
                            m_code = "\n".join(lines[m_start - 1 : m_end]).rstrip()
                            combined = f"{class_header}\n{m_code}" if class_header else m_code
                            sections.append((f"class {node.name}.{m.name}", combined.strip()))
            cursor = end + 1

    _flush_header(len(lines))
    _emit_buffered_header()
    return sections or [("Code", text.strip())]


def _split_java_sections(
    text: str,
    max_body_tokens: int,
    count_fn: Callable[[str], int],
) -> list[tuple[str, str]]:
    """Class and method-aware splitter for Java retaining parent class/annotation context."""
    lines = text.splitlines()
    n = len(lines)
    sections: list[tuple[str, str]] = []

    i = 0
    preamble: list[str] = []
    while i < n:
        line = lines[i]
        stripped = line.strip()

        # Collect annotations immediately preceding a class declaration
        ann_start = i
        if stripped.startswith("@"):
            j = i
            while j < n and (lines[j].strip().startswith("@") or not lines[j].strip()):
                j += 1
            if j < n and _JAVA_CLASS_RE.match(lines[j]):
                class_match = _JAVA_CLASS_RE.match(lines[j])
                class_line_idx = j
            else:
                class_match = None
                class_line_idx = i
        else:
            class_match = _JAVA_CLASS_RE.match(line)
            class_line_idx = i

        if class_match is None:
            preamble.append(line)
            i += 1
            continue

        if preamble and any(p.strip() for p in preamble):
            sections.append(("Package / Imports", "\n".join(preamble).strip()))
            preamble = []

        class_name = class_match.group(1)
        # Find balanced brace block for the class
        depth = 0
        opened = False
        end_idx = class_line_idx
        for k in range(class_line_idx, n):
            depth += lines[k].count("{") - lines[k].count("}")
            if "{" in lines[k]:
                opened = True
            end_idx = k
            if opened and depth <= 0:
                break

        class_block = "\n".join(lines[ann_start : end_idx + 1]).strip()
        if count_fn(class_block) <= max_body_tokens:
            sections.append((f"class {class_name}", class_block))
            i = end_idx + 1
            continue

        # Large class: extract class header (annotations + class signature) and split methods
        sig_end = class_line_idx
        while sig_end <= end_idx and "{" not in lines[sig_end]:
            sig_end += 1
        class_header = "\n".join(lines[ann_start : sig_end + 1]).strip()

        # Walk inside class body at depth == 1 to extract methods
        method_sections: list[tuple[str, str]] = []
        m_idx = sig_end + 1
        body_depth = 1
        pending_annotations: list[str] = []

        while m_idx < end_idx:
            cur = lines[m_idx]
            cur_s = cur.strip()

            if body_depth == 1 and cur_s.startswith("@"):
                pending_annotations.append(cur)
                m_idx += 1
                continue

            m_match = _JAVA_METHOD_RE.match(cur) if body_depth == 1 else None
            if m_match is not None:
                m_name = m_match.group(1)
                m_lines = [*pending_annotations, cur]
                pending_annotations = []
                m_depth = cur.count("{") - cur.count("}")
                m_opened = "{" in cur
                m_idx += 1
                while m_idx < end_idx and (not m_opened or m_depth > 0):
                    nxt = lines[m_idx]
                    m_lines.append(nxt)
                    m_depth += nxt.count("{") - nxt.count("}")
                    if "{" in nxt:
                        m_opened = True
                    m_idx += 1
                method_code = "\n".join(m_lines).rstrip()
                combined = f"{class_header}\n    // ...\n{method_code}\n}}"
                method_sections.append((f"{class_name}.{m_name}", combined))
                continue

            pending_annotations = []
            body_depth += cur.count("{") - cur.count("}")
            m_idx += 1

        if method_sections:
            sections.extend(method_sections)
        else:
            sections.append((f"class {class_name}", class_block))
        i = end_idx + 1

    if preamble and any(p.strip() for p in preamble):
        sections.append(("Module Tail", "\n".join(preamble).strip()))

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


def _pack_units_with_overlap(
    units: list[str],
    separator: str,
    target_tokens: int,
    max_tokens: int,
    overlap_ratio: float,
    count_fn: Callable[[str], int],
) -> list[str]:
    """Pack text units into chunks <= max_tokens with intra-section overlap only."""
    if not units:
        return []

    chunks: list[str] = []
    current_units: list[str] = []
    overlap_budget = min(
        max(0, int(target_tokens * overlap_ratio)),
        max(0, max_tokens // 2),
    )

    for unit in units:
        if not unit.strip():
            continue

        candidate = separator.join([*current_units, unit]) if current_units else unit
        if current_units and count_fn(candidate) > max_tokens:
            chunks.append(separator.join(current_units))

            overlap_units: list[str] = []
            for prev in reversed(current_units):
                trial = separator.join([prev, *overlap_units]) if overlap_units else prev
                if count_fn(trial) <= overlap_budget:
                    overlap_units.insert(0, prev)
                else:
                    break

            current_units = [*overlap_units, unit]
            # If overlap + new unit still exceeds max_tokens, drop overlap for this boundary
            if count_fn(separator.join(current_units)) > max_tokens:
                current_units = [unit]
        else:
            current_units.append(unit)

    if current_units:
        chunks.append(separator.join(current_units))

    return chunks


def _split_by_words(
    text: str,
    max_tokens: int,
    overlap_ratio: float,
    count_fn: Callable[[str], int],
) -> list[str]:
    """Final fallback: split oversized single lines/sentences along word boundaries."""
    words = text.split()
    if not words:
        return []
    chunks: list[str] = []
    start = 0
    n = len(words)

    while start < n:
        # Grow window using binary search so we respect any custom/BGE token_counter
        lo, hi = 1, n - start
        best = 1
        while lo <= hi:
            mid = (lo + hi) // 2
            if count_fn(" ".join(words[start : start + mid])) <= max_tokens:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1

        end = start + best
        chunks.append(" ".join(words[start:end]))
        if end >= n:
            break

        overlap_words = int(best * overlap_ratio)
        step = max(1, best - overlap_words)
        start += step

    return chunks


def _split_recursive(
    text: str,
    target_tokens: int,
    max_tokens: int,
    overlap_ratio: float,
    count_fn: Callable[[str], int],
) -> list[str]:
    """Recursively split oversized text: paragraphs -> sentences -> lines -> words."""
    if count_fn(text) <= max_tokens:
        return [text]

    # Level 1: Paragraphs (\n\n)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paragraphs) > 1:
        expanded: list[str] = []
        for p in paragraphs:
            expanded.extend(
                _split_recursive(p, target_tokens, max_tokens, overlap_ratio, count_fn)
            )
        return _pack_units_with_overlap(
            expanded, "\n\n", target_tokens, max_tokens, overlap_ratio, count_fn
        )

    # Level 2: Sentences
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(text) if s.strip()]
    if len(sentences) > 1:
        expanded_s: list[str] = []
        for s in sentences:
            if count_fn(s) <= max_tokens:
                expanded_s.append(s)
            else:
                expanded_s.extend(
                    _split_by_words(s, max_tokens, overlap_ratio, count_fn)
                )
        return _pack_units_with_overlap(
            expanded_s, " ", target_tokens, max_tokens, overlap_ratio, count_fn
        )

    # Level 3: Lines (useful for oversized code blocks or lists)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) > 1:
        expanded_l: list[str] = []
        for ln in lines:
            if count_fn(ln) <= max_tokens:
                expanded_l.append(ln)
            else:
                expanded_l.extend(
                    _split_by_words(ln, max_tokens, overlap_ratio, count_fn)
                )
        return _pack_units_with_overlap(
            expanded_l, "\n", target_tokens, max_tokens, overlap_ratio, count_fn
        )

    # Level 4: Word boundaries
    return _split_by_words(text, max_tokens, overlap_ratio, count_fn)


def _split_sections_by_doc_type(
    doc_type: str,
    page_text: str,
    max_body_tokens: int,
    count_fn: Callable[[str], int],
) -> list[tuple[str, str]]:
    """Dispatch section extraction strategy based on RawDocument.doc_type."""
    if doc_type == "code:python":
        return _split_python_ast(page_text, max_body_tokens, count_fn)
    if doc_type == "code:java":
        return _split_java_sections(page_text, max_body_tokens, count_fn)
    if doc_type.startswith("code:"):
        return _split_code_sections(page_text)
    if doc_type in ("markdown", "pdf"):
        return _split_markdown_sections(page_text)
    # Plain text (.txt) and any other prose type
    return [("Document", page_text.strip())]


def chunk_document(
    doc: RawDocument,
    *,
    target_tokens: int = 400,
    max_tokens: int = 500,
    overlap_ratio: float = 0.12,
    date_added: str | None = None,
    tags: tuple[str, ...] = (),
    token_counter: Callable[[str], int] | None = None,
    chat_id: str | None = None,
) -> list[Chunk]:
    """Split a RawDocument into structure-aware, token-bounded, context-enriched Chunks."""
    added = date_added or datetime.now(timezone.utc).date().isoformat()
    stem = Path(doc.source_file).stem.replace(" ", "_")
    effective_max = min(max_tokens, BGE_MAX_TOKENS)

    def _count(t: str) -> int:
        return count_tokens(t, token_counter=token_counter)

    all_chunks: list[Chunk] = []
    chunk_counter = 0

    for page_num, page_text in doc.pages:
        if not page_text.strip():
            continue

        # Estimate a conservative header budget for section-level AST/Java decisions
        sample_header = f"[Document: {doc.source_file} | Section: Class.method]"
        if page_num is not None:
            sample_header += f" | Page: {page_num}"
        approx_body_budget = max(32, effective_max - _count(sample_header + "\n"))

        sections = _split_sections_by_doc_type(
            doc.doc_type, page_text, approx_body_budget, _count
        )

        for section_title, body in sections:
            header = f"[Document: {doc.source_file} | Section: {section_title}"
            if page_num is not None:
                header += f" | Page: {page_num}"
            header += "]"

            prefix_tokens = _count(header + "\n")
            body_max_tokens = max(16, effective_max - prefix_tokens)
            body_target_tokens = min(target_tokens, body_max_tokens)

            if doc.doc_type.startswith("code:"):
                # Code sections are already logical units; only split recursively if oversized
                passages = _split_recursive(
                    body, body_target_tokens, body_max_tokens, overlap_ratio, _count
                )
            else:
                blocks = _split_atomic_blocks(body)
                expanded_blocks: list[str] = []
                for blk in blocks:
                    if _count(blk) <= body_max_tokens:
                        expanded_blocks.append(blk)
                    else:
                        expanded_blocks.extend(
                            _split_recursive(
                                blk, body_target_tokens, body_max_tokens, overlap_ratio, _count
                            )
                        )
                passages = _pack_units_with_overlap(
                    expanded_blocks,
                    "\n\n",
                    body_target_tokens,
                    body_max_tokens,
                    overlap_ratio,
                    _count,
                )

            for passage in passages:
                if not passage.strip():
                    continue
                chunk_counter += 1
                page_tag = f"::p{page_num}" if page_num is not None else ""
                chunk_id = f"{stem}{page_tag}::c{chunk_counter}"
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
                        chat_id=chat_id,
                    )
                )

    return all_chunks
