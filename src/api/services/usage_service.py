"""Service for recording LLM usage and computing daily used/remaining summaries."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from api.repositories.usage_repository import UsageRepository
from rag.config import ProviderUsageLimit, Settings
from rag.models import AnswerResult


def _parse_provider_and_model(provider_used: str, default_provider: str) -> tuple[str, str]:
    raw = (provider_used or "").strip()
    if not raw:
        return default_provider.lower(), ""
    if ":" in raw:
        prov, model = raw.split(":", 1)
        return prov.strip().lower(), model.strip()
    return raw.lower(), ""


class UsageService:
    """Records per-request token usage and builds provider quota summaries."""

    def __init__(self, usage_repo: UsageRepository, settings: Settings) -> None:
        self._repo = usage_repo
        self._settings = settings

    def record_result(self, chat_id: str, result: AnswerResult) -> None:
        """Persist usage for an AnswerResult (skips if no provider and not cached)."""
        provider, model = _parse_provider_and_model(
            result.provider_used, self._settings.llm.provider
        )
        if not result.provider_used and not result.cache_hit and result.usage is None:
            return

        usage = result.usage
        self._repo.add(
            chat_id=chat_id,
            provider=provider,
            model=model,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
            total_tokens=usage.total_tokens if usage else 0,
            cache_hit=result.cache_hit,
        )

    def _limit_for(self, provider: str) -> ProviderUsageLimit:
        limits = self._settings.usage_limits
        if provider == "gemini":
            return limits.gemini
        if provider == "groq":
            return limits.groq
        if provider == "ollama":
            return limits.ollama
        return ProviderUsageLimit(requests_per_day=0, tokens_per_day=0, unlimited=True)

    def get_summary(self) -> dict[str, Any]:
        """Return today's and all-time usage grouped by provider with remaining budgets."""
        now_utc = datetime.now(timezone.utc)
        today_start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)

        today_map = self._repo.aggregate_by_provider(since=today_start)
        total_map = self._repo.aggregate_by_provider(since=None)

        known_providers = ["gemini", "groq", "ollama"]
        for prov in (*today_map.keys(), *total_map.keys()):
            if prov not in known_providers:
                known_providers.append(prov)

        providers_out: list[dict[str, Any]] = []
        for prov in known_providers:
            limit_cfg = self._limit_for(prov)
            today_stats = today_map.get(prov, {})
            total_stats = total_map.get(prov, {})

            req_used = today_stats.get("requests", 0)
            tok_used = today_stats.get("total_tokens", 0)

            req_limit = 0 if limit_cfg.unlimited else limit_cfg.requests_per_day
            tok_limit = 0 if limit_cfg.unlimited else limit_cfg.tokens_per_day

            req_remaining = (
                None if (limit_cfg.unlimited or req_limit <= 0) else max(0, req_limit - req_used)
            )
            tok_remaining = (
                None if (limit_cfg.unlimited or tok_limit <= 0) else max(0, tok_limit - tok_used)
            )

            providers_out.append(
                {
                    "provider": prov,
                    "requests_used": req_used,
                    "tokens_used": tok_used,
                    "requests_limit": req_limit,
                    "requests_remaining": req_remaining,
                    "tokens_limit": tok_limit,
                    "tokens_remaining": tok_remaining,
                    "total_requests": total_stats.get("requests", 0),
                    "total_tokens": total_stats.get("total_tokens", 0),
                    "unlimited": limit_cfg.unlimited,
                    "limit_mode": "unlimited_local" if limit_cfg.unlimited else "estimated_from_config",
                }
            )

        return {
            "date_utc": today_start.date().isoformat(),
            "providers": providers_out,
        }
