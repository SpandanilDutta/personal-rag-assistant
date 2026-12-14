"""Unit tests for post-LLM citation validation."""

from __future__ import annotations

from rag.generation.validator import validate_citations
from rag.models import Chunk, RetrievedChunk


def _retrieved(chunk_id: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk=Chunk(
            chunk_id=chunk_id,
            text="Some passage",
            source_file="notes.md",
            page=None,
            section_title="Sec",
            doc_type="markdown",
            date_added="2026-12-10",
        ),
        score=0.8,
    )


def test_keeps_valid_citations_and_strips_fabricated_ones() -> None:
    retrieved = [_retrieved("notes::c1"), _retrieved("notes::c2")]
    raw = (
        "Chroma is used locally [notes::c1]. "
        "It also uses magic [fake_doc::c99]. "
        "BM25 comes in Phase 2 [notes::c2]."
    )

    result = validate_citations(raw, retrieved)

    assert result.valid_citations == ["notes::c1", "notes::c2"]
    assert result.invalid_citations == ["fake_doc::c99"]
    assert "[fake_doc::c99]" not in result.cleaned_answer
    assert "[notes::c1]" in result.cleaned_answer
    assert "[notes::c2]" in result.cleaned_answer


def test_preserves_markdown_links_and_array_subscripts() -> None:
    retrieved = [_retrieved("code::c1")]
    raw = "See [docs](https://example.com) and items[0] in [code::c1]."

    result = validate_citations(raw, retrieved)

    assert result.valid_citations == ["code::c1"]
    assert result.invalid_citations == []
    assert "[docs](https://example.com)" in result.cleaned_answer
    assert "items[0]" in result.cleaned_answer


def test_preserves_indentation_inside_fenced_code_blocks() -> None:
    retrieved = [_retrieved("code::c1")]
    raw = (
        "Here is the method [code::c1]:\n\n"
        "```python\n"
        "class Service:\n"
        "    def run(self):\n"
        "        return True\n"
        "```"
    )

    result = validate_citations(raw, retrieved)

    assert "    def run(self):" in result.cleaned_answer
    assert "        return True" in result.cleaned_answer
