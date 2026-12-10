"""Intent and scope classifier for context-aware RAG routing."""

from __future__ import annotations

import re

from rag.models import IntentType, RetrievedChunk

_CODE_SIGNAL_RE = re.compile(
    r"(```|@\w+|\b(?:def|async\s+def|class|interface|public|private|protected|"
    r"function|const|let|var|import|from|return|throws?|try|catch|except)\b|"
    r"\w+\(\)|=>|::|\{\s*$)",
    re.MULTILINE,
)

_CODE_QUESTION_RE = re.compile(
    r"\b(explain\s+this\s+code|line\s+by\s+line|annotation|method|function|"
    r"class|bug|exception|refactor|stack\s*trace|snippet|what\s+does\s+this\s+do)\b",
    re.IGNORECASE,
)

_OUT_OF_SCOPE_RE = re.compile(
    r"\b(cricket|football|soccer|nba|nfl|ipl|match\s+score|world\s+cup|"
    r"weather|forecast|temperature\s+in|horoscope|astrology|recipe|cook|"
    r"celebrity|movie\s+ticket|stock\s+price|bitcoin\s+price|joke)\b",
    re.IGNORECASE,
)

_TECH_DOMAIN_RE = re.compile(
    r"\b(python|java|spring|spring\s+boot|javascript|typescript|react|node|"
    r"sql|postgres|postgresql|mysql|redis|docker|kubernetes|git|api|rest|graphql|"
    r"http|microservice|transaction|transactional|locking|concurrency|thread|async|"
    r"rag|embedding|vector|llm|prompt|chunk|chromadb|chroma|bm25|algorithm|"
    r"data\s+structure|dependency\s+injection|orm|hibernate|jpa|kafka|linux|bash|"
    r"testing|pytest|junit|unit\s+test|compiler|runtime|memory|cache|caching|"
    r"authentication|authorization|oauth|jwt|encryption|regex|database|index)\b",
    re.IGNORECASE,
)


def classify_intent(
    question: str,
    retrieved: list[RetrievedChunk],
    min_relevance_score: float,
    *,
    pasted_code: str | None = None,
) -> IntentType:
    """Route query without blindly rejecting on low vector similarity.

    Order of precedence:
    1. Code understanding if user pasted code, asked about code syntax/annotations,
       or retrieved code chunks are relevant to a code-focused question.
    2. Document-grounded if top retrieval score meets min_relevance_score.
    3. Out-of-scope if clearly unrelated to docs, code, or technical topics.
    4. Technical knowledge if within software/engineering scope.
    """
    has_pasted_code = bool(pasted_code and pasted_code.strip())
    has_code_syntax = bool(_CODE_SIGNAL_RE.search(question))
    asks_about_code = bool(_CODE_QUESTION_RE.search(question))
    has_code_chunks = any(
        r.chunk.doc_type.startswith("code:") and r.score >= (min_relevance_score * 0.5)
        for r in retrieved
    )

    if has_pasted_code or has_code_syntax or (asks_about_code and (has_code_chunks or _TECH_DOMAIN_RE.search(question))):
        return IntentType.CODE_UNDERSTANDING

    best_score = max((r.score for r in retrieved), default=0.0)
    if retrieved and best_score >= min_relevance_score:
        return IntentType.DOCUMENT_GROUNDED

    if _OUT_OF_SCOPE_RE.search(question):
        return IntentType.OUT_OF_SCOPE

    if _TECH_DOMAIN_RE.search(question):
        return IntentType.TECHNICAL_KNOWLEDGE

    return IntentType.OUT_OF_SCOPE
