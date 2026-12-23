"""Local offline Ollama LLMClient adapter via HTTP."""

from __future__ import annotations

import json
from collections.abc import Iterator

import httpx

from rag.models import TokenUsage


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
        self.last_usage: TokenUsage | None = None

    @staticmethod
    def _extract_usage(data: dict) -> TokenUsage | None:
        if "prompt_eval_count" not in data and "eval_count" not in data:
            return None
        prompt_tokens = int(data.get("prompt_eval_count", 0) or 0)
        completion_tokens = int(data.get("eval_count", 0) or 0)
        return TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
        )

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        self.last_usage = None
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
        self.last_usage = self._extract_usage(data)
        return str(data.get("message", {}).get("content", "")).strip()

    def generate_stream(self, system_prompt: str, user_prompt: str) -> Iterator[str]:
        """Yield text chunks incrementally from Ollama's NDJSON /api/chat stream."""
        self.last_usage = None
        payload = {
            "model": self._model,
            "stream": True,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "options": {
                "temperature": self._temperature,
                "num_predict": self._max_tokens,
            },
        }
        with httpx.stream(
            "POST", self._endpoint, json=payload, timeout=self._timeout
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line:
                    continue
                data = json.loads(line)
                if data.get("done"):
                    usage = self._extract_usage(data)
                    if usage is not None:
                        self.last_usage = usage
                content = str(data.get("message", {}).get("content", ""))
                if content:
                    yield content
