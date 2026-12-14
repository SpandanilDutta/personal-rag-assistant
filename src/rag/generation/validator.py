"""Post-LLM citation parser and validator."""

from __future__ import annotations

import re
from dataclasses import dataclass

from rag.models import RetrievedChunk

# Matches [chunk_id] tokens not followed by '(' (to ignore markdown links [text](url)).
_CITATION_BRACKET_RE = re.compile(r"\[([^\[\]\n]+?)\](?!\()")


@dataclass(frozen=True)
class ValidationResult:
    """Result of verifying LLM citations against retrieved chunk IDs."""

    cleaned_answer: str
    valid_citations: list[str]
    invalid_citations: list[str]


def _looks_like_citation_token(token: str, valid_ids: set[str]) -> bool:
    """Distinguish chunk citation brackets from ordinary code subscripts like [0] or [i]."""
    if token in valid_ids:
        return True
    # Chunk IDs follow '<stem>::c<n>' or '<stem>::p<n>::c<n>'; also catch fabricated doc refs
    if "::" in token:
        return True
    if re.search(r"\.(?:pdf|md|txt|py|java|js|ts)\b", token, re.IGNORECASE):
        return True
    if re.search(r"\bp\.\s*\d+\b", token, re.IGNORECASE):
        return True
    return False


def validate_citations(
    answer_text: str,
    retrieved: list[RetrievedChunk],
) -> ValidationResult:
    """Verify every cited chunk ID exists in retrieved; strip invalid citations."""
    valid_ids = {r.chunk.chunk_id for r in retrieved}
    valid_seen: list[str] = []
    invalid_seen: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        raw_inner = match.group(1).strip()
        if not _looks_like_citation_token(raw_inner, valid_ids):
            return match.group(0)

        if raw_inner in valid_ids:
            if raw_inner not in valid_seen:
                valid_seen.append(raw_inner)
            return f"[{raw_inner}]"

        if raw_inner not in invalid_seen:
            invalid_seen.append(raw_inner)
        return ""

    cleaned = _CITATION_BRACKET_RE.sub(_replace, answer_text)
    # Clean up extra spaces left behind after non-whitespace when an invalid citation is stripped
    cleaned = re.sub(r"(?<=\S)[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r" +([.,;:!?])", r"\1", cleaned).strip()

    return ValidationResult(
        cleaned_answer=cleaned,
        valid_citations=valid_seen,
        invalid_citations=invalid_seen,
    )
