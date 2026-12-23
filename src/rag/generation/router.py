"""Intent, scope, and answer-depth classifier for context-aware RAG routing."""

from __future__ import annotations

import re

from rag.models import AnswerDepth, IntentType, RetrievedChunk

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

_DEBUG_RE = re.compile(
    r"\b(bug|error|exception|stack\s*trace|traceback|failing|failed|fix|broken|crash|why\s+is\s+this)\b",
    re.IGNORECASE,
)
_COMPARISON_RE = re.compile(
    r"\b(difference|differences|compare|comparison|vs\.?|versus|tabular|table|pros\s+and\s+cons|when\s+to\s+use)\b",
    re.IGNORECASE,
)
_DEEP_ANALYSIS_RE = re.compile(
    r"\b(proper\s+analysis|deep\s+dive|internally|under\s+the\s+hood|trade-?offs?|architecture|in\s+detail|thorough|line\s+by\s+line)\b",
    re.IGNORECASE,
)
_IMPLEMENTATION_RE = re.compile(
    r"\b(implement|write\s+code|example|how\s+to\s+build|refactor|snippet|create\s+a)\b",
    re.IGNORECASE,
)
_QUICK_RE = re.compile(
    r"^(?:what\s+is|define|syntax\s+for|command\s+for|briefly|tldr)\b",
    re.IGNORECASE,
)


def classify_intent(
    question: str,
    retrieved: list[RetrievedChunk],
    min_relevance_score: float,
    *,
    pasted_code: str | None = None,
    chat_history: list[tuple[str, str]] | None = None,
    web_search: bool = False,
) -> IntentType:
    """Route query without rejecting valid technical questions or follow-ups.

    Order of precedence:
    1. Code understanding if user pasted code, used code syntax/annotations,
       or asked a code question with retrieved/prior code context.
    2. Document-grounded if top retrieval score meets min_relevance_score.
    3. Out-of-scope if explicitly unrelated (sports, weather, recipes, etc.).
    4. Default to TECHNICAL_KNOWLEDGE for natural-language queries & follow-ups.
    """
    has_pasted_code = bool(pasted_code and pasted_code.strip())
    has_code_syntax = bool(_CODE_SIGNAL_RE.search(question))
    asks_about_code = bool(_CODE_QUESTION_RE.search(question))
    has_code_chunks = any(
        r.chunk.doc_type.startswith("code:") and r.score >= (min_relevance_score * 0.5)
        for r in retrieved
    )
    history_has_code = bool(
        chat_history
        and any(_CODE_SIGNAL_RE.search(content) for _role, content in chat_history)
    )

    best_score = max((r.score for r in retrieved), default=0.0)
    top_is_code = bool(
        retrieved
        and retrieved[0].chunk.doc_type.startswith("code:")
        and retrieved[0].score >= min_relevance_score
    )

    if (
        has_pasted_code
        or has_code_syntax
        or top_is_code
        or (asks_about_code and (has_code_chunks or history_has_code))
    ):
        return IntentType.CODE_UNDERSTANDING

    if retrieved and best_score >= min_relevance_score:
        return IntentType.DOCUMENT_GROUNDED

    if _OUT_OF_SCOPE_RE.search(question) and not web_search:
        return IntentType.OUT_OF_SCOPE

    return IntentType.TECHNICAL_KNOWLEDGE


def classify_answer_depth(
    question: str,
    intent: IntentType,
    *,
    pasted_code: str | None = None,
) -> AnswerDepth:
    """Infer the appropriate answer depth and structure from the user's question."""
    if _DEBUG_RE.search(question):
        return AnswerDepth.DEBUGGING
    if _COMPARISON_RE.search(question):
        return AnswerDepth.COMPARISON
    if _DEEP_ANALYSIS_RE.search(question):
        return AnswerDepth.DEEP_ANALYSIS
    if _IMPLEMENTATION_RE.search(question):
        return AnswerDepth.IMPLEMENTATION
    if pasted_code and pasted_code.strip():
        return AnswerDepth.DEEP_ANALYSIS
    if intent == IntentType.CODE_UNDERSTANDING:
        return AnswerDepth.DEEP_ANALYSIS
    if _QUICK_RE.search(question.strip()) and len(question.split()) <= 10:
        return AnswerDepth.QUICK
    return AnswerDepth.CONCEPTUAL
