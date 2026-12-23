"""Gemini free-tier LLMClient adapter using google-genai."""

from __future__ import annotations

from collections.abc import Iterator

from google import genai
from google.genai import types

from rag.models import TokenUsage


class GeminiLLMClient:
    """Calls Gemini models via the official google-genai SDK."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash",
        temperature: float = 0.2,
        max_tokens: int = 1024,
    ) -> None:
        if not api_key:
            raise ValueError(
                "GEMINI_API_KEY is required when llm.provider is 'gemini'. "
                "Set it in .env or switch LLM_PROVIDER to 'groq' or 'ollama'."
            )
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._temperature = temperature
        self._max_tokens = max_tokens
        self.last_usage: TokenUsage | None = None

    @staticmethod
    def _extract_usage(obj: object) -> TokenUsage | None:
        meta = getattr(obj, "usage_metadata", None)
        if meta is None:
            return None
        prompt_tokens = int(getattr(meta, "prompt_token_count", 0) or 0)
        completion_tokens = int(getattr(meta, "candidates_token_count", 0) or 0)
        total_tokens = int(getattr(meta, "total_token_count", 0) or (prompt_tokens + completion_tokens))
        return TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        self.last_usage = None
        response = self._client.models.generate_content(
            model=self._model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=self._temperature,
                max_output_tokens=self._max_tokens,
            ),
        )
        self.last_usage = self._extract_usage(response)
        return (response.text or "").strip()

    def generate_stream(self, system_prompt: str, user_prompt: str) -> Iterator[str]:
        """Yield text chunks incrementally using Gemini streaming."""
        self.last_usage = None
        stream = self._client.models.generate_content_stream(
            model=self._model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=self._temperature,
                max_output_tokens=self._max_tokens,
            ),
        )
        for chunk in stream:
            usage = self._extract_usage(chunk)
            if usage is not None:
                self.last_usage = usage
            text = getattr(chunk, "text", None)
            if text:
                yield str(text)
