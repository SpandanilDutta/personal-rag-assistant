"""Task-complexity tiered LLM router with graceful provider fallback."""

from __future__ import annotations

from collections.abc import Iterator, Mapping

from rag.config import TieredRoutingSettings
from rag.interfaces import LLMClient
from rag.models import IntentType, TokenUsage


class TieredLLMRouter:
    """Routes prompts across Ollama (routine), Groq (medium), and Gemini (complex).

    Implements the LLMClient protocol via ``generate()`` and exposes
    ``generate_with_metadata()`` so ``answer_question()`` can pass intent and
    retrieval context signals without altering ``interfaces.py``.
    """

    def __init__(
        self,
        providers: Mapping[str, LLMClient],
        settings: TieredRoutingSettings | None = None,
        provider_labels: Mapping[str, str] | None = None,
    ) -> None:
        if not providers:
            raise ValueError("TieredLLMRouter requires at least one configured LLM provider.")
        self._providers = dict(providers)
        self._settings = settings or TieredRoutingSettings(enabled=True)
        self._labels = dict(provider_labels or {})
        self.last_provider_used: str = ""
        self.last_usage: TokenUsage | None = None

    def select_primary_provider(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        intent: IntentType | None = None,
        retrieved_count: int = 0,
        has_pasted_code: bool = False,
    ) -> str:
        """Choose the target tier ('ollama', 'groq', or 'gemini') for this task."""
        total_chars = len(system_prompt) + len(user_prompt)

        # Complex / large-context -> Gemini
        if total_chars > self._settings.medium_max_chars:
            return "gemini"
        if intent == IntentType.CODE_UNDERSTANDING and (
            has_pasted_code or retrieved_count >= 3
        ):
            return "gemini"
        if retrieved_count >= 4:
            return "gemini"

        # Routine / short -> Ollama (zero API cost)
        if (
            total_chars <= self._settings.short_max_chars
            and retrieved_count <= 2
            and not has_pasted_code
        ):
            return "ollama"

        # Medium / low-latency -> Groq
        return "groq"

    def _candidate_order(self, primary: str) -> list[str]:
        ordered: list[str] = []
        for name in (primary, *self._settings.fallback_order, *self._providers.keys()):
            if name in self._providers and name not in ordered:
                ordered.append(name)
        return ordered

    def generate_with_metadata(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        intent: IntentType | None = None,
        retrieved_count: int = 0,
        has_pasted_code: bool = False,
    ) -> tuple[str, str]:
        """Generate a response, falling back across providers if the primary fails."""
        primary = self.select_primary_provider(
            system_prompt,
            user_prompt,
            intent=intent,
            retrieved_count=retrieved_count,
            has_pasted_code=has_pasted_code,
        )
        candidates = self._candidate_order(primary)
        errors: list[str] = []

        self.last_usage = None
        for name in candidates:
            client = self._providers[name]
            try:
                text = client.generate(system_prompt, user_prompt)
                label = self._labels.get(name, name)
                self.last_provider_used = label
                self.last_usage = getattr(client, "last_usage", None)
                return text, label
            except Exception as exc:  # noqa: BLE001 - fall back to next configured tier
                errors.append(f"{name}: {exc}")

        raise RuntimeError(
            "All configured LLM providers failed during tiered routing: "
            + "; ".join(errors)
        )

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        """LLMClient-compatible entrypoint using prompt size for tier selection."""
        text, _ = self.generate_with_metadata(system_prompt, user_prompt)
        return text

    def generate_stream_with_metadata(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        intent: IntentType | None = None,
        retrieved_count: int = 0,
        has_pasted_code: bool = False,
    ) -> tuple[Iterator[str], str]:
        """Return (token_iterator, provider_label), falling back before first token if needed."""
        primary = self.select_primary_provider(
            system_prompt,
            user_prompt,
            intent=intent,
            retrieved_count=retrieved_count,
            has_pasted_code=has_pasted_code,
        )
        candidates = self._candidate_order(primary)
        errors: list[str] = []

        self.last_usage = None
        for name in candidates:
            client = self._providers[name]
            label = self._labels.get(name, name)
            stream_fn = getattr(client, "generate_stream", None)
            try:
                if callable(stream_fn):
                    raw_iter = iter(stream_fn(system_prompt, user_prompt))
                    first = next(raw_iter, None)

                    def _chained(
                        first_tok: str | None = first,
                        rest: Iterator[str] = raw_iter,
                        used_client: LLMClient = client,
                    ) -> Iterator[str]:
                        try:
                            if first_tok is not None:
                                yield first_tok
                            yield from rest
                        finally:
                            self.last_usage = getattr(used_client, "last_usage", None)

                    self.last_provider_used = label
                    return _chained(), label

                text = client.generate(system_prompt, user_prompt)
                self.last_provider_used = label
                self.last_usage = getattr(client, "last_usage", None)
                return iter([text] if text else []), label
            except Exception as exc:  # noqa: BLE001 - fall back to next configured tier
                errors.append(f"{name}: {exc}")

        raise RuntimeError(
            "All configured LLM providers failed during tiered routing: "
            + "; ".join(errors)
        )

    def generate_stream(self, system_prompt: str, user_prompt: str) -> Iterator[str]:
        stream, _ = self.generate_stream_with_metadata(system_prompt, user_prompt)
        return stream
