"""Free DuckDuckGo web search adapter implementing WebSearchClient."""

from __future__ import annotations

import logging

from rag.models import WebSearchResult

logger = logging.getLogger(__name__)


class DuckDuckGoSearchClient:
    """Fetches web search snippets via DuckDuckGo (ddgs / duckduckgo_search) with zero API key."""

    def search(self, query: str, max_results: int = 5) -> list[WebSearchResult]:
        clean_query = (query or "").strip()
        if not clean_query or max_results <= 0:
            return []

        try:
            try:
                from ddgs import DDGS  # type: ignore[import-not-found]
            except ImportError:
                from duckduckgo_search import DDGS  # type: ignore[import-not-found]

            raw_results = DDGS().text(clean_query, max_results=max_results)
            results: list[WebSearchResult] = []
            for item in raw_results or []:
                title = str(item.get("title") or "").strip()
                url = str(item.get("href") or item.get("url") or "").strip()
                snippet = str(item.get("body") or item.get("snippet") or "").strip()
                if url:
                    results.append(
                        WebSearchResult(
                            title=title or url,
                            url=url,
                            snippet=snippet,
                        )
                    )
            return results
        except Exception as exc:  # noqa: BLE001 - fail gracefully when offline or rate-limited
            logger.warning("DuckDuckGo web search failed: %s", exc)
            return []
