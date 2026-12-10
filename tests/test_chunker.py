"""Unit tests for structure-aware chunking, AST/Java splitting, recursion, and token limits."""

from __future__ import annotations

from rag.ingest.chunker import chunk_document
from rag.models import RawDocument


def _word_counter(text: str) -> int:
    """Deterministic offline token counter (1 token per whitespace word)."""
    return len(text.split())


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

    chunks = chunk_document(
        doc,
        target_tokens=100,
        max_tokens=150,
        date_added="2026-12-10",
        token_counter=_word_counter,
    )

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
    intro = " ".join(["word"] * 25)
    doc = RawDocument(
        source_file="guide.md",
        doc_type="markdown",
        pages=[(None, f"# Spec\n{intro}\n\n{table}\n\n{code}")],
    )

    chunks = chunk_document(
        doc,
        target_tokens=45,
        max_tokens=65,
        overlap_ratio=0.0,
        token_counter=_word_counter,
    )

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

    chunks = chunk_document(
        doc,
        target_tokens=30,
        max_tokens=45,
        overlap_ratio=0.0,
        token_counter=_word_counter,
    )
    assert any(numbered in c.text for c in chunks), "Numbered list was split"


def test_python_ast_splits_large_class_with_parent_class_context() -> None:
    py_code = (
        "import os\n\n"
        "@dataclass\n"
        "class OrderService:\n"
        "    \"\"\"Handles order lifecycle.\"\"\"\n\n"
        "    def create_order(self, item_id: str) -> bool:\n"
        "        # validate item and persist order\n"
        "        status = 'created'\n"
        "        return bool(item_id and status)\n\n"
        "    def cancel_order(self, order_id: str) -> bool:\n"
        "        # mark order as cancelled in database\n"
        "        status = 'cancelled'\n"
        "        return bool(order_id and status)\n\n"
        "def helper():\n"
        "    return 42\n"
    )
    doc = RawDocument(
        source_file="app/orders.py",
        doc_type="code:python",
        pages=[(None, py_code)],
    )

    # Small max_tokens forces OrderService to split into method chunks
    chunks = chunk_document(
        doc,
        target_tokens=35,
        max_tokens=45,
        overlap_ratio=0.0,
        token_counter=_word_counter,
    )

    method_chunks = [c for c in chunks if c.section_title.startswith("OrderService.") or c.section_title.startswith("class OrderService.")]
    assert len(method_chunks) >= 2
    for mc in method_chunks:
        assert "class OrderService:" in mc.text, "Parent class header missing from method chunk"
    assert any(c.section_title == "def helper" for c in chunks)


def test_python_syntax_error_falls_back_cleanly() -> None:
    broken_py = "def broken(:\n    return 1\n\ndef valid():\n    return 2\n"
    doc = RawDocument(
        source_file="broken.py",
        doc_type="code:python",
        pages=[(None, broken_py)],
    )

    chunks = chunk_document(doc, target_tokens=50, max_tokens=80, token_counter=_word_counter)
    assert len(chunks) >= 1
    assert any("def valid" in c.text for c in chunks)


def test_java_class_splits_methods_retaining_class_and_annotations() -> None:
    java_code = (
        "package com.example;\n\n"
        "@Service\n"
        "public class PaymentService {\n"
        "    @Transactional\n"
        "    public void charge(String accountId, int cents) {\n"
        "        validateAccount(accountId);\n"
        "        int fee = cents / 10;\n"
        "        ledger.debit(accountId, cents + fee);\n"
        "        System.out.println(\"charged \" + accountId + \" amount \" + cents);\n"
        "    }\n\n"
        "    public void refund(String accountId, int cents) {\n"
        "        validateAccount(accountId);\n"
        "        ledger.credit(accountId, cents);\n"
        "        System.out.println(\"refunded \" + accountId + \" amount \" + cents);\n"
        "    }\n"
        "}\n"
    )
    doc = RawDocument(
        source_file="PaymentService.java",
        doc_type="code:java",
        pages=[(None, java_code)],
    )

    chunks = chunk_document(
        doc,
        target_tokens=36,
        max_tokens=48,
        overlap_ratio=0.0,
        token_counter=_word_counter,
    )

    method_chunks = [c for c in chunks if c.section_title.startswith("PaymentService.")]
    assert len(method_chunks) == 2
    for mc in method_chunks:
        assert "@Service" in mc.text
        assert "public class PaymentService {" in mc.text
    assert any("@Transactional" in mc.text for mc in method_chunks)


def test_recursive_paragraph_and_sentence_fallback_on_oversized_txt() -> None:
    s1 = "First sentence explains ingestion in detail with several clear words."
    s2 = "Second sentence explains vector storage using local Chroma collections."
    s3 = "Third sentence explains citation validation after LLM generation."
    s4 = "Fourth sentence explains fallback behavior when documents are missing."
    txt = f"{s1} {s2} {s3} {s4}"

    doc = RawDocument(
        source_file="notes.txt",
        doc_type="text",
        pages=[(None, txt)],
    )

    max_tok = 30
    chunks = chunk_document(
        doc,
        target_tokens=24,
        max_tokens=max_tok,
        overlap_ratio=0.15,
        token_counter=_word_counter,
    )

    assert len(chunks) >= 2
    for ch in chunks:
        assert _word_counter(ch.text) <= max_tok


def test_overlap_applies_within_split_section_not_across_headings() -> None:
    long_sec_a = (
        "Alpha one sentence here. Alpha two sentence here. "
        "Alpha three sentence here. Alpha four sentence here. "
        "Alpha five sentence here."
    )
    sec_b = "Beta unique content only."
    doc = RawDocument(
        source_file="sections.md",
        doc_type="markdown",
        pages=[(None, f"# Section A\n{long_sec_a}\n\n# Section B\n{sec_b}")],
    )

    chunks = chunk_document(
        doc,
        target_tokens=20,
        max_tokens=26,
        overlap_ratio=0.25,
        token_counter=_word_counter,
    )

    sec_b_chunks = [c for c in chunks if c.section_title == "Section B"]
    assert len(sec_b_chunks) == 1
    assert "Alpha" not in sec_b_chunks[0].text


def test_strict_token_limit_including_prefix() -> None:
    # Long source_file & section_title consume significant prefix tokens
    body = " ".join(f"word{i}" for i in range(60))
    doc = RawDocument(
        source_file="very/long/nested/path/to/architecture_spec.md",
        doc_type="markdown",
        pages=[(3, f"# Detailed Retrieval Architecture Section\n{body}")],
    )

    max_tok = 35
    chunks = chunk_document(
        doc,
        target_tokens=28,
        max_tokens=max_tok,
        overlap_ratio=0.1,
        token_counter=_word_counter,
    )

    assert len(chunks) >= 2
    for ch in chunks:
        assert ch.text.startswith("[Document: very/long/nested/path/to/architecture_spec.md")
        assert _word_counter(ch.text) <= max_tok
