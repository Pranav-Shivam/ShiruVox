import asyncio
from typing import Any

from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.voice.types import ToolResult
from app.voice.tools.base import Tool
from app.voice.tools.web_search import WebSearchTool


class DeepResearchTool(Tool):
    name = "deep_research"
    description = ("Perform thorough, multi-step research on a topic. Runs in the "
                    "background; the user is told it's in progress and gets the result "
                    "when ready.")
    parameters = {
        "type": "object",
        "properties": {"topic": {"type": "string", "description": "The research question or topic."}},
        "required": ["topic"],
    }
    is_background = True

    def __init__(self, web_search: WebSearchTool) -> None:
        self.web_search = web_search

    async def run(self, topic: str, **_: Any) -> ToolResult:
        search_result = await self.web_search.run(query=topic, max_results=6)
        prompt = [
            ChatMessage(role="system", content=(
                "You are a research analyst. Using the search results below, write a "
                "concise, well-structured answer. Cite sources inline. Keep it "
                "spoken-friendly: a few short paragraphs."
            )),
            ChatMessage(role="user", content=f"Topic: {topic}\n\nSearch results:\n{search_result.content}"),
        ]
        text = await asyncio.to_thread(lambda: get_provider("openai").complete(prompt).text)
        return self._ok(text, topic=topic)
