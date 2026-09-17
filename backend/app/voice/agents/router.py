import asyncio
from dataclasses import dataclass

from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.voice.agents.base import Agent
from app.voice.json_utils import parse_json_loosely
from core.logging import get_logger

log = get_logger(__name__)


@dataclass
class Route:
    intent: str
    tool: str | None = None
    reason: str = ""


class RouterAgent(Agent):
    name = "router"
    system_prompt = (
        "You are the router for a voice assistant named Shiru. Classify the "
        "user's request and choose exactly one route. Respond with ONLY a JSON "
        "object, no other text: {\"intent\": \"chat|tool|plan\", "
        "\"tool\": <tool name or null>, \"reason\": <short>}.\n\n"
        "Guidance:\n"
        "- chat: greetings, opinions, simple questions you can answer directly.\n"
        "- tool: a single clear action using one of the available tools.\n"
        "- plan: multi-step or ambiguous tasks needing several actions.\n"
        "Prefer the cheapest route that fully satisfies the request."
    )

    async def act(self, utterance: str, available_tools: list[str]) -> Route:
        messages = [
            ChatMessage(role="system", content=self.system_prompt),
            ChatMessage(role="user", content=f"Available tools: {available_tools}\n\nUser: {utterance}"),
        ]
        try:
            text = await asyncio.to_thread(lambda: get_provider(self.provider_name).complete(messages, model=self.model).text)
            data = parse_json_loosely(text)
            if data is None:
                raise ValueError("router reply did not contain parseable JSON")
            return Route(intent=data.get("intent", "chat"), tool=data.get("tool"), reason=data.get("reason", ""))
        except Exception as e:
            log.warning(f"Router failed ({e}); defaulting to chat")
            return Route(intent="chat", reason="router-fallback")
