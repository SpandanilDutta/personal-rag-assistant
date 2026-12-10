"""Gemini free-tier LLMClient adapter using google-genai."""

from __future__ import annotations

from google import genai
from google.genai import types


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

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        response = self._client.models.generate_content(
            model=self._model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=self._temperature,
                max_output_tokens=self._max_tokens,
            ),
        )
        return (response.text or "").strip()
