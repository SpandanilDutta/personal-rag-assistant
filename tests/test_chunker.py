"""Unit tests for structure-aware chunking and contextual enrichment."""

from __future__ import annotations

from rag.ingest.chunker import chunk_document
from rag.models import RawDocument


def test_markdown_heading_splits_and_context_prefix() -> None:
    doc = RawDocument(
        source_file="notes/architecture.md",
        doc_type="markdown",
        pages=[
            (
                None,
                "# Overview\n"
                "This is the overview paragraph.\n\n"
                "## Retrieval Flow\n"
                "The retriever fetches top K chunks from Chroma.",
            )
        ],
    )

    chunks = chunk_document(doc, target_tokens=100, max_tokens=150, date_added="2026-12-10")

    assert len(chunks) == 2
    assert chunks[0].section_title == "Overview"
    assert chunks[0].text.startswith("[Document: notes/architecture.md | Section: Overview]")
    assert chunks[1].section_title == "Retrieval Flow"
    assert chunks[1].text.startswith(
        "[Document: notes/architecture.md | Section: Retrieval Flow]"
    )
    assert chunks[0].chunk_id != chunks[1].chunk_id


def test_preserves_markdown_table_and_code_block_intact() -> None:
    table = (
        "| Layer | Choice |\n"
        "|---|---|\n"
        "| Vector | Chroma |\n"
        "| Embed | BGE |"
    )
    code = "```python\ndef hello():\n    return 'world'\n```"
    intro = " ".join(["word"] * 30)
    doc = RawDocument(
        source_file="guide.md",
        doc_type="markdown",
        pages=[(None, f"# Spec\n{intro}\n\n{table}\n\n{code}")],
    )

    # Small max_tokens forces splitting between blocks, but table & code must stay whole
    chunks = chunk_document(doc, target_tokens=45, max_tokens=60, overlap_ratio=0.0)

    joined_texts = [c.text for c in chunks]
    assert any(table in t for t in joined_texts), "Table was split across chunks"
    assert any(code in t for t in joined_texts), "Code block was split across chunks"


def test_preserves_numbered_list_intact() -> None:
    numbered = (
        "1. First step in the pipeline.\n"
        "2. Second step in the pipeline.\n"
        "3. Third step in the pipeline."
    )
    doc = RawDocument(
        source_file="steps.md",
        doc_type="markdown",
        pages=[(None, f"# Steps\nIntro text.\n\n{numbered}")],
    )

    chunks = chunk_document(doc, target_tokens=20, max_tokens=30, overlap_ratio=0.0)
    assert any(numbered in c.text for c in chunks), "Numbered list was split"


def test_code_document_splits_by_logical_definitions() -> None:
    py_code = (
        "import os\n\n"
        "class OrderService:\n"
        "    def create(self):\n"
        "        return True\n\n"
        "def helper():\n"
        "    return 42\n"
    )
    doc = RawDocument(
        source_file="app/orders.py",
        doc_type="code:python",
        pages=[(None, py_code)],
    )

    chunks = chunk_document(doc, target_tokens=100, max_tokens=200)
    titles = [c.section_title for c in chunks]

    assert any("class OrderService" in t for t in titles)
    assert any("def helper" in t for t in titles)
    assert all(c.doc_type == "code:python" for c in chunks)
