import asyncio

from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.voice.agents.base import Agent
from app.voice.json_utils import parse_json_loosely
from app.voice.types import Plan
from core.logging import get_logger

log = get_logger(__name__)


class PlannerAgent(Agent):
    name = "planner"
    system_prompt = (
        "You are the planning module of the Shiru voice assistant. Break the "
        "user's request into a short ordered list of concrete steps and decide "
        "which tools are needed. Respond with ONLY a JSON object, no other text:\n"
        "{\"goal\": str, \"steps\": [str], \"requires_tools\": [str], "
        "\"is_background\": bool, \"reasoning\": str}.\n"
        "Set is_background=true only if the work will take many seconds "
        "(e.g. deep research across many sources). Keep steps minimal."
    )

    async def act(self, utterance: str, available_tools: list[str]) -> Plan:
        messages = [
            ChatMessage(role="system", content=self.system_prompt),
            ChatMessage(role="user", content=f"Available tools: {available_tools}\n\nRequest: {utterance}"),
        ]
        try:
            text = await asyncio.to_thread(lambda: get_provider(self.provider_name).complete(messages, model=self.model).text)
            data = parse_json_loosely(text)
            if data is None:
                raise ValueError("planner reply did not contain parseable JSON")
            return Plan(
                goal=data.get("goal", utterance),
                steps=data.get("steps", []),
                requires_tools=data.get("requires_tools", []),
                is_background=bool(data.get("is_background", False)),
                reasoning=data.get("reasoning", ""),
            )
        except Exception as e:
            log.warning(f"Planner failed ({e}); returning trivial plan")
            return Plan(goal=utterance, steps=[utterance], reasoning="planner-fallback")
