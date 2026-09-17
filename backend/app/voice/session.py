from __future__ import annotations

from typing import Optional

from app.voice.agents.planner import PlannerAgent
from app.voice.agents.router import RouterAgent
from app.voice.event_bus import EventBus
from app.voice.memory import MemoryManager
from app.voice.orchestrator import Orchestrator
from app.voice.tools.registry import build_registry
from core.db import get_db_client
from core.utils.id import generate_id


class VoiceSession:
    """Composition root for one voice conversation, bound to one authenticated
    user. Ported from shiru/core/app.py's ShiruApp, minus with_local_audio()
    (see Task 13 for the local sounddevice transport, built on this same class)."""

    def __init__(self, user_id: str, session_id: Optional[str] = None, provider_name: str = "ollama") -> None:
        self.user_id = user_id
        self.session_id = session_id or generate_id()
        self.provider_name = provider_name

        self.client = get_db_client()
        self.bus = EventBus()
        self.memory = MemoryManager(user_id=user_id, session_id=self.session_id)
        self.tools = build_registry(user_id=user_id)
        self.router = RouterAgent(provider_name=provider_name)
        self.planner = PlannerAgent(provider_name=provider_name)
        self.orchestrator = Orchestrator(
            self.client, self.bus, self.memory, self.tools, self.router, self.planner,
            provider_name=provider_name,
        )

    async def start(self) -> None:
        self.bus.start()

    async def shutdown(self) -> None:
        await self.orchestrator.shutdown()
        await self.bus.stop()
