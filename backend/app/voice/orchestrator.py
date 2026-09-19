from __future__ import annotations

import asyncio
import re

from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.voice.event_bus import EventBus
from app.voice.json_utils import parse_json_loosely
from app.voice.memory import MemoryManager
from app.voice.tools.base import ToolRegistry
from app.voice.types import Event, EventType, Role, Turn
from core.logging import get_logger

log = get_logger(__name__)

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
MAX_TOOL_ITERS = 4

SYSTEM_PROMPT = (
    "You are Shiru, a helpful, warm, and concise voice assistant. You are "
    "speaking out loud, so keep replies natural and conversational — short "
    "sentences, no markdown, no bullet lists, no emoji. When you use "
    "information from tools or memory, weave it in naturally."
)

# Deviation 2: app.llm.LLMProvider has no native tool-calling API, so tool
# availability is described in the prompt itself, and the model is asked to
# reply with EITHER a direct answer OR this exact JSON envelope.
_TOOL_LOOP_INSTRUCTIONS = (
    "\n\nYou may use tools to help answer. Available tools:\n{tool_specs}\n\n"
    "If you need a tool, respond with ONLY this JSON object and nothing else:\n"
    '{{"tool_calls": [{{"name": "<tool name>", "arguments": {{...}}}}]}}\n'
    "Otherwise, answer directly in plain conversational text."
)


class Orchestrator:
    def __init__(self, client, bus: EventBus, memory: MemoryManager, tools: ToolRegistry,
                 router, planner, provider_name: str = "openai") -> None:
        self.client = client
        self.bus = bus
        self.memory = memory
        self.tools = tools
        self.router = router
        self.planner = planner
        self.provider_name = provider_name

        self._active_task: asyncio.Task | None = None
        self._background_tasks: set[asyncio.Task] = set()
        self._speaking = False

        bus.subscribe(EventType.TRANSCRIPT_FINAL, self._on_transcript)
        bus.subscribe(EventType.SPEECH_STARTED, self._on_speech_started)

    async def _on_speech_started(self, _: Event) -> None:
        if self._speaking and self._active_task and not self._active_task.done():
            self._active_task.cancel()
            await self.bus.publish(Event(EventType.BARGE_IN))

    async def _on_transcript(self, event: Event) -> None:
        text = event.payload.get("text", "").strip()
        if not text:
            return
        if self._active_task and not self._active_task.done():
            self._active_task.cancel()
        self._active_task = asyncio.create_task(self._handle(text))

    async def _handle(self, text: str) -> None:
        try:
            await self.memory.add_turn(self.client, Turn(Role.USER, text))
            await self.bus.publish(Event(EventType.ASSISTANT_THINKING))

            tool_names = [t.name for t in self.tools.all()]
            route = await self.router.act(text, tool_names)

            if route.intent == "plan":
                await self._run_plan(text)
            elif route.intent == "tool":
                await self._run_tool_loop(text)
            else:
                await self._respond(text)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.exception("Handling failed")
            await self.bus.publish(Event(EventType.ERROR, {"error": str(e)}))
            await self._speak_text("Sorry, something went wrong on my end.")

    async def _run_plan(self, text: str) -> None:
        plan = await self.planner.act(text, [t.name for t in self.tools.all()])
        bg_tool = next((t for t in self.tools.all() if t.is_background and t.name in plan.requires_tools), None)
        if plan.is_background or bg_tool is not None:
            await self._dispatch_background(text, bg_tool.name if bg_tool else "deep_research")
            return
        await self._run_tool_loop(text)

    async def _dispatch_background(self, text: str, tool_name: str) -> None:
        await self._speak_text("Got it — I'm looking into that now. I'll let you know when I have it.")

        async def _bg() -> None:
            try:
                tool = self.tools.get(tool_name)
                arg_key = "topic"
                if tool:
                    props = tool.parameters.get("properties", {})
                    required = tool.parameters.get("required", [])
                    arg_key = (required or list(props.keys()) or ["topic"])[0]
                result = await self.tools.execute(tool_name, {arg_key: text})
                await self.bus.publish(Event(EventType.BACKGROUND_RESULT, {"tool": tool_name, "result": result.content}))
                await self.memory.add_turn(self.client, Turn(Role.TOOL, result.content, meta={"tool": tool_name}))
                await self._speak_text("Here's what I found. " + result.content)
            except Exception:
                log.exception("Background task failed")
                await self._speak_text("I couldn't finish that research, sorry.")

        task = asyncio.create_task(_bg())
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

    async def _run_tool_loop(self, text: str) -> None:
        tool_specs = "\n".join(f"- {t.name}: {t.description} (parameters: {t.parameters})" for t in self.tools.all())
        system_prompt = SYSTEM_PROMPT + _TOOL_LOOP_INSTRUCTIONS.format(tool_specs=tool_specs or "(none available)")
        messages = await self.memory.build_context(self.client, text, system_prompt)

        for _ in range(MAX_TOOL_ITERS):
            reply_text = await asyncio.to_thread(lambda: get_provider(self.provider_name).complete(messages).text)
            parsed = parse_json_loosely(reply_text)
            calls = parsed.get("tool_calls") if isinstance(parsed, dict) else None

            if not calls:
                if reply_text.strip():
                    await self._speak_text(reply_text)
                    await self.memory.add_turn(self.client, Turn(Role.ASSISTANT, reply_text))
                return

            messages.append(ChatMessage(role="assistant", content=reply_text))
            for call in calls:
                name = call.get("name", "")
                arguments = call.get("arguments") or {}

                tool = self.tools.get(name)
                if tool and tool.is_background:
                    await self._dispatch_background(text, name)
                    return

                await self.bus.publish(Event(EventType.TOOL_CALL, {"name": name, "args": arguments}))
                result = await self.tools.execute(name, arguments)
                await self.bus.publish(Event(EventType.TOOL_RESULT, {"name": name, "ok": result.ok}))
                messages.append(ChatMessage(role="user", content=f"[Tool result: {name}] {result.content[:4000]}"))

        await self._respond_from_messages(messages)

    async def _respond(self, text: str) -> None:
        messages = await self.memory.build_context(self.client, text, SYSTEM_PROMPT)
        await self._respond_from_messages(messages)

    async def _respond_from_messages(self, messages: list[ChatMessage]) -> None:
        await self.bus.publish(Event(EventType.TTS_STARTED))
        self._speaking = True
        buffer, full = "", ""
        try:
            provider = get_provider(self.provider_name)
            for token in await asyncio.to_thread(lambda: list(provider.stream(messages))):
                buffer += token
                full += token
                await self.bus.publish(Event(EventType.ASSISTANT_TOKEN, {"token": token}))
                parts = _SENTENCE_END.split(buffer)
                if len(parts) > 1:
                    for sentence in parts[:-1]:
                        if sentence.strip():
                            await self.bus.publish(Event(EventType.TTS_CHUNK, {"text": sentence.strip()}))
                    buffer = parts[-1]
            if buffer.strip():
                await self.bus.publish(Event(EventType.TTS_CHUNK, {"text": buffer.strip()}))
        except asyncio.CancelledError:
            raise
        finally:
            self._speaking = False
            await self.bus.publish(Event(EventType.TTS_FINISHED))
        if full.strip():
            await self.bus.publish(Event(EventType.ASSISTANT_REPLY, {"text": full}))
            await self.memory.add_turn(self.client, Turn(Role.ASSISTANT, full))

    async def _speak_text(self, text: str) -> None:
        await self.bus.publish(Event(EventType.TTS_STARTED))
        self._speaking = True
        try:
            for sentence in _SENTENCE_END.split(text):
                sentence = sentence.strip()
                if sentence:
                    await self.bus.publish(Event(EventType.ASSISTANT_TOKEN, {"token": sentence + " "}))
                    await self.bus.publish(Event(EventType.TTS_CHUNK, {"text": sentence}))
        finally:
            self._speaking = False
            await self.bus.publish(Event(EventType.TTS_FINISHED))

    async def shutdown(self) -> None:
        for t in list(self._background_tasks):
            t.cancel()
        if self._active_task:
            self._active_task.cancel()
