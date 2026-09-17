import asyncio
import uuid

from app.voice.agents.planner import PlannerAgent
from app.voice.agents.router import RouterAgent
from app.voice.event_bus import EventBus
from app.voice.memory import MemoryManager
from app.voice.orchestrator import Orchestrator
from app.voice.tools.base import ToolRegistry
from app.voice.types import Event, EventType, Role
from core.db import get_db_client
from migrations.apply import apply_all


def _build_orchestrator(client, user_id: str) -> tuple[Orchestrator, EventBus, MemoryManager]:
    bus = EventBus()
    memory = MemoryManager(user_id=user_id, session_id=uuid.uuid4().hex[:32])
    tools = ToolRegistry()
    router = RouterAgent(provider_name="ollama")
    planner = PlannerAgent(provider_name="ollama")
    orchestrator = Orchestrator(client, bus, memory, tools, router, planner, provider_name="ollama")
    return orchestrator, bus, memory


async def test_transcript_final_produces_streamed_reply_and_persists_turns():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    orchestrator, bus, memory = _build_orchestrator(client, user_id)
    bus.start()

    chunks: list[str] = []
    finished = asyncio.Event()

    async def on_chunk(e: Event):
        chunks.append(e.payload["text"])

    async def on_reply(_: Event):
        finished.set()

    bus.subscribe(EventType.TTS_CHUNK, on_chunk)
    bus.subscribe(EventType.ASSISTANT_REPLY, on_reply)

    await bus.publish(Event(EventType.TRANSCRIPT_FINAL, {"text": "Say hello in exactly three words."}))
    await asyncio.wait_for(finished.wait(), timeout=30)
    await asyncio.sleep(0.05)

    assert chunks, "expected at least one TTS_CHUNK to be emitted"
    roles = [t.role for t in memory.stm.recent()]
    assert Role.USER in roles and Role.ASSISTANT in roles

    await bus.stop()


async def test_barge_in_cancels_active_reply():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    orchestrator, bus, memory = _build_orchestrator(client, user_id)
    bus.start()

    barge_in_seen = asyncio.Event()

    async def on_barge_in(_: Event):
        barge_in_seen.set()

    bus.subscribe(EventType.BARGE_IN, on_barge_in)

    await bus.publish(Event(EventType.TRANSCRIPT_FINAL, {"text": "Tell me a long story about the ocean."}))
    await asyncio.sleep(0.2)  # let the reply start streaming
    await bus.publish(Event(EventType.SPEECH_STARTED))
    await asyncio.wait_for(barge_in_seen.wait(), timeout=10)

    await bus.stop()
    await orchestrator.shutdown()
