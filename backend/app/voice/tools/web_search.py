from typing import Any

import httpx

from app.voice.types import ToolResult
from app.voice.tools.base import Tool
from core.config import Settings


class WebSearchTool(Tool):
    name = "web_search"
    description = ("Search the web for current information, news, facts, or anything not "
                    "in the assistant's knowledge. Returns a list of result snippets.")
    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "The search query."},
            "max_results": {"type": "integer", "description": "How many results to return (default 5)."},
        },
        "required": ["query"],
    }

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def run(self, query: str, max_results: int = 5, **_: Any) -> ToolResult:
        provider = self.settings.voice_web_search_provider
        if provider == "tavily" and self.settings.voice_tavily_api_key:
            return await self._tavily(query, max_results)
        if provider == "searxng":
            return await self._searxng(query, max_results)
        return await self._duckduckgo(query, max_results)

    async def _duckduckgo(self, query: str, k: int) -> ToolResult:
        from ddgs import DDGS

        results = []
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=k):
                results.append(f"{r.get('title', '')}: {r.get('body', '')} ({r.get('href', '')})")
        if not results:
            return self._ok("No results found.")
        return self._ok("\n".join(f"{i + 1}. {r}" for i, r in enumerate(results)))

    async def _tavily(self, query: str, k: int) -> ToolResult:
        async with httpx.AsyncClient(timeout=20) as c:
            resp = await c.post("https://api.tavily.com/search", json={
                "api_key": self.settings.voice_tavily_api_key, "query": query,
                "max_results": k, "include_answer": True,
            })
            resp.raise_for_status()
            data = resp.json()
        lines = [f"Answer: {data['answer']}"] if data.get("answer") else []
        lines += [f"{i + 1}. {r['title']}: {r['content']} ({r['url']})" for i, r in enumerate(data.get("results", []))]
        return self._ok("\n".join(lines) or "No results.")

    async def _searxng(self, query: str, k: int) -> ToolResult:
        async with httpx.AsyncClient(timeout=20) as c:
            resp = await c.get(f"{self.settings.voice_searxng_url}/search", params={"q": query, "format": "json"})
            resp.raise_for_status()
            data = resp.json()
        lines = [f"{i + 1}. {r.get('title', '')}: {r.get('content', '')} ({r.get('url', '')})"
                 for i, r in enumerate(data.get("results", [])[:k])]
        return self._ok("\n".join(lines) or "No results.")
