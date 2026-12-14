"""Groq free-tier LLMClient adapter."""

from __future__ import annotations

from collections.abc import Iterator

from groq import Groq


class GroqLLMClient:
    """Calls Groq-hosted models via the official groq SDK."""

    def __init__(
        self,
        api_key: str,
        model: str = "llama-3.1-8b-instant",
        temperature: float = 0.2,
        max_tokens: int = 1024,
        timeout_seconds: int = 60,
    ) -> None:
        if not api_key:
            raise ValueError(
                "GROQ_API_KEY is required when llm.provider is 'groq'. "
                "Set it in .env or switch LLM_PROVIDER to 'gemini' or 'ollama'."
            )
        self._client = Groq(api_key=api_key, timeout=float(timeout_seconds))
        self._model = model
        self._temperature = temperature
        self._max_tokens = max_tokens

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        completion = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=self._temperature,
            max_tokens=self._max_tokens,
        )
        content = completion.choices[0].message.content or ""
        return content.strip()

    def generate_stream(self, system_prompt: str, user_prompt: str) -> Iterator[str]:
        """Yield text chunks incrementally using Groq streaming."""
        stream = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=self._temperature,
            max_tokens=self._max_tokens,
            stream=True,
        )
        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            text = getattr(delta, "content", None)
            if text:
                yield str(text)
