import asyncio
from typing import Any

from app.search.service import SearchService
from app.voice.types import ToolResult
from app.voice.tools.base import Tool
from core.db import get_db_client


class QueryDocumentsTool(Tool):
    name = "query_documents"
    description = ("Search the user's own uploaded PDFs and YouTube videos for relevant "
                    "information. Use this when the user asks about content from their own "
                    "documents or videos, not general web knowledge.")
    parameters = {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "What to search for."}},
        "required": ["query"],
    }

    def __init__(self, user_id: str) -> None:
        # user_id is bound here, at ToolRegistry-construction time, from the
        # WebSocket connection's authenticated JWT (see Task 10/12) — it is
        # never accepted as a tool-call argument, so this tool is structurally
        # incapable of returning another user's document content.
        self.user_id = user_id
        self._search = SearchService()

    async def run(self, query: str, **_: Any) -> ToolResult:
        client = get_db_client()
        hits = await asyncio.to_thread(self._search.global_search, client, self.user_id, query, 5)
        if not hits:
            return self._ok("No matching content found in your documents or videos.")

        lines = []
        for hit in hits:
            location = f"page {hit.page_number}" if hit.page_number is not None else (
                f"t={hit.timestamp_seconds:.0f}s" if hit.timestamp_seconds is not None else "?"
            )
            lines.append(f"[{location}] {hit.text}")
        return self._ok("\n\n".join(lines))
