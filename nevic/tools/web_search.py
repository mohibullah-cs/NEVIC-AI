"""Live web search. Uses DuckDuckGo via `ddgs` (no key) or Tavily (optional key)."""
import logging

import requests

from ..config import load_settings
from .registry import ToolError, registry

log = logging.getLogger(__name__)


def _duckduckgo(query: str, limit: int) -> list[dict]:
    try:
        from ddgs import DDGS
    except ImportError:
        raise ToolError("Search package missing. Run: pip install -r requirements.txt") from None
    try:
        hits = DDGS(timeout=10).text(query, max_results=limit)
    except Exception as exc:  # ddgs raises several network and rate-limit errors
        if "no results" in str(exc).lower():
            return []
        log.warning("DuckDuckGo search failed: %s", type(exc).__name__)
        raise ToolError("Web search failed (network problem or rate limit). Try again shortly.") from None
    return [{"title": h.get("title"), "url": h.get("href"), "snippet": h.get("body")} for h in hits]


def _tavily(query: str, limit: int, api_key: str) -> list[dict]:
    try:
        response = requests.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {api_key}"},
            json={"query": query, "max_results": limit},
            timeout=(10, 30),
        )
        response.raise_for_status()
        hits = response.json()["results"]
    except (requests.RequestException, ValueError, KeyError):
        raise ToolError("Tavily search failed. Check TAVILY_API_KEY and your connection.") from None
    return [{"title": h.get("title"), "url": h.get("url"), "snippet": h.get("content")} for h in hits]


@registry.tool(
    "Search the web for current information. Returns page titles, links and short snippets.",
    {"query": {"type": "string", "description": "Search terms"},
     "max_results": {"type": "integer", "description": "1 to 8, default 5"}},
    ["query"],
)
def web_search(query: str, max_results: int = 5):
    query = query.strip()
    if not query:
        raise ToolError("The search query is empty.")
    limit = max(1, min(8, max_results))
    settings = load_settings()

    provider = settings.search_provider
    if provider == "auto":
        provider = "tavily" if settings.tavily_api_key else "duckduckgo"
    if provider == "tavily":
        if not settings.tavily_api_key:
            raise ToolError("SEARCH_PROVIDER is tavily but TAVILY_API_KEY is not set.")
        hits = _tavily(query[:400], limit, settings.tavily_api_key)
    else:
        hits = _duckduckgo(query[:400], limit)

    results = [{"title": str(h["title"] or "")[:150], "url": h["url"],
                "snippet": str(h["snippet"] or "")[:350]}
               for h in hits if str(h.get("url") or "").startswith(("http://", "https://"))]
    return {"query": query, "provider": provider, "results": results[:limit]}
