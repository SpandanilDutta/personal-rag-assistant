"""Local offline Ollama LLMClient adapter via HTTP."""

from __future__ import annotations

import httpx


class OllamaLLMClient:
    """Calls a locally running Ollama server via /api/chat."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "llama3.1:8b",
        temperature: float = 0.2,
        max_tokens: int = 1024,
        timeout_seconds: int = 60,
    ) -> None:
        self._endpoint = f"{base_url.rstrip('/')}/api/chat"
        self._model = model
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._timeout = float(timeout_seconds)

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        payload = {
            "model": self._model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "options": {
                "temperature": self._temperature,
                "num_predict": self._max_tokens,
            },
        }
        response = httpx.post(self._endpoint, json=payload, timeout=self._timeout)
        response.raise_for_status()
        data = response.json()
        return str(data.get("message", {}).get("content", "")).strip()
