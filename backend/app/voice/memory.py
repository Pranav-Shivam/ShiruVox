from __future__ import annotations

import asyncio
from collections import deque
from typing import Any

from app.llm.base import ChatMessage
from app.voice.repository import VoiceFactRepository, VoiceTurnRepository
from app.voice.schema import VoiceFactSchema, VoiceTurnSchema
from app.voice.types import Role, Turn
from app.vectorstore.store import VectorStore
from core.utils.id import generate_id

SHORT_TERM_MAX_TURNS = 12
TOP_K = 5
PERSIST_MIN_SALIENCE = 0.35


class ShortTermMemory:
    def __init__(self, max_turns: int = SHORT_TERM_MAX_TURNS) -> None:
        self._turns: deque[Turn] = deque(maxlen=max_turns)

    def add(self, turn: Turn) -> None:
        self._turns.append(turn)

    def recent(self) -> list[Turn]:
        return list(self._turns)


class LongTermMemory:
    """Semantic (Chroma, one collection per user) + episodic (Postgres) durable memory."""

    def __init__(self, user_id: str) -> None:
        self.user_id = user_id
        self._turns = VoiceTurnRepository()
        self._facts = VoiceFactRepository()
        self._vector_store = VectorStore(source_id=f"voice_memory_{user_id}")

    async def add(self, client, turn: Turn, session_id: str, salience: float) -> None:
        row = await asyncio.to_thread(
            self._turns.insert, client,
            VoiceTurnSchema(id=generate_id(), user_id=self.user_id, session_id=session_id,
                             role=turn.role.value, content=turn.content, salience=salience),
        )
        if salience < PERSIST_MIN_SALIENCE:
            return
        await asyncio.to_thread(
            self._vector_store.add, ids=[row.id], documents=[turn.content],
            metadatas=[{"role": turn.role.value, "session_id": session_id}],
        )

    async def recall(self, query: str, top_k: int = TOP_K) -> list[str]:
        hits = await asyncio.to_thread(self._vector_store.query, query_text=query, n_results=top_k)
        return [h["document"] for h in hits]

    def remember_fact(self, client, text: str, source_turn_id: str = "") -> None:
        self._facts.insert(client, VoiceFactSchema(id=generate_id(), user_id=self.user_id,
                                                     text=text, source_turn_id=source_turn_id or None))

    def all_facts(self, client) -> list[str]:
        return [f.text for f in self._facts.list_by_user(client, self.user_id)]


class MemoryManager:
    """Facade combining STM + LTM with a cheap salience heuristic — ported verbatim
    from shiru/memory/manager.py's MemoryManager, Postgres/Chroma-backed instead of
    SQLite/global-Chroma-collection."""

    def __init__(self, user_id: str, session_id: str) -> None:
        self.user_id = user_id
        self.session_id = session_id
        self.stm = ShortTermMemory()
        self.ltm = LongTermMemory(user_id)

    @staticmethod
    def _salience(turn: Turn) -> float:
        text = turn.content.strip().lower()
        if len(text) < 8:
            return 0.05
        score = min(len(text) / 400.0, 0.5)
        cues = (
            "remember", "my name", "i live", "i work", "i like", "i prefer",
            "deadline", "important", "always", "never", "password", "schedule",
            "project", "decided", "plan to",
        )
        score += 0.2 * sum(cue in text for cue in cues)
        return max(0.0, min(score, 1.0))

    async def add_turn(self, client, turn: Turn) -> None:
        self.stm.add(turn)
        if turn.role in (Role.USER, Role.ASSISTANT):
            await self.ltm.add(client, turn, self.session_id, self._salience(turn))

    async def build_context(self, client, query: str, system_prompt: str) -> list[ChatMessage]:
        messages: list[ChatMessage] = [ChatMessage(role="system", content=system_prompt)]

        facts = await asyncio.to_thread(self.ltm.all_facts, client)
        if facts:
            messages.append(ChatMessage(role="system", content="Known facts about the user:\n- " + "\n- ".join(facts)))

        recalled = await self.ltm.recall(query)
        if recalled:
            messages.append(ChatMessage(role="system", content="Relevant memories:\n- " + "\n- ".join(recalled)))

        for turn in self.stm.recent():
            messages.append(ChatMessage(role=turn.role.value, content=turn.content))
        return messages
