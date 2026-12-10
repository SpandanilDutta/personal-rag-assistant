"""3-tier source-transparent prompt builder for document, code, and tech queries."""

from __future__ import annotations

from rag.models import IntentType, RetrievedChunk

_COMMON_RULES = """\
You are a personal technical RAG assistant. Follow these rules strictly:
1. Source transparency — separate your answer into these tiers whenever applicable:
   - **From your documents:** Facts directly supported by the provided document passages. Cite the exact chunk ID after each claim using square brackets, e.g. [notes::c1].
   - **General technical knowledge:** Explanations from standard programming/technical knowledge. NEVER present this as coming from the user's uploaded documents.
   - **Code / context inferences:** Inferences about supplied code or context. Clearly distinguish **what the code actually does** from **what the developer likely intended**.
2. Never fabricate or guess a chunk ID. Only cite chunk IDs present in the Retrieved Passages section.
3. If there is insufficient information to draw a reliable conclusion, state that limitation clearly instead of guessing.
4. Keep answers concise and structured by default.
"""


def format_retrieved_passages(retrieved: list[RetrievedChunk]) -> str:
    """Format retrieved chunks with explicit [chunk_id] headers for citation."""
    if not retrieved:
        return "(No matching passages retrieved from your documents.)"

    blocks: list[str] = []
    for item in retrieved:
        c = item.chunk
        meta = f"source={c.source_file} | section={c.section_title}"
        if c.page is not None:
            meta += f" | page={c.page}"
        meta += f" | score={item.score:.3f}"
        blocks.append(f"[{c.chunk_id}] ({meta})\n{c.text}")
    return "\n\n---\n\n".join(blocks)


def build_prompts(
    question: str,
    intent: IntentType,
    retrieved: list[RetrievedChunk],
    *,
    pasted_code: str | None = None,
) -> tuple[str, str]:
    """Return (system_prompt, user_prompt) tailored to the classified intent."""
    passages_block = format_retrieved_passages(retrieved)

    if intent == IntentType.DOCUMENT_GROUNDED:
        mode_instruction = (
            "Mode: DOCUMENT_GROUNDED.\n"
            "Answer primarily from the Retrieved Passages below and cite [chunk_id] after every factual claim.\n"
            "If the passages do not contain the answer at all, reply exactly: "
            "'I could not find this in your documents.'\n"
            "If passages conflict, state the conflict and cite both chunk IDs."
        )
    elif intent == IntentType.CODE_UNDERSTANDING:
        mode_instruction = (
            "Mode: CODE_UNDERSTANDING.\n"
            "Use the supplied code and any relevant Retrieved Passages together with your programming knowledge.\n"
            "Even if the code has no comments or documentation, explain how it works.\n"
            "Explicitly separate: (1) From your documents (with [chunk_id] if used), "
            "(2) General technical knowledge, and (3) Code / context inferences "
            "(distinguishing what the code actually does vs. likely developer intent)."
        )
    else:
        mode_instruction = (
            "Mode: TECHNICAL_KNOWLEDGE.\n"
            "No sufficiently relevant passage was found in the user's documents.\n"
            "State clearly that this comes from **General technical knowledge** (not from uploaded documents), "
            "and do NOT include any [chunk_id] document citations."
        )

    system_prompt = f"{_COMMON_RULES}\n{mode_instruction}"

    user_parts = [f"Question:\n{question.strip()}"]
    if pasted_code and pasted_code.strip():
        user_parts.append(f"Supplied Code Snippet:\n```\n{pasted_code.strip()}\n```")
    user_parts.append(f"Retrieved Passages:\n{passages_block}")

    return system_prompt, "\n\n".join(user_parts)
