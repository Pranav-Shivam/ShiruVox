from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Awaitable, Callable

from app.voice.types import Event, EventType
from core.logging import get_logger

log = get_logger(__name__)

Handler = Callable[[Event], Awaitable[None]]


class EventBus:
    def __init__(self) -> None:
        self._subs: dict[EventType, list[Handler]] = defaultdict(list)
        self._wildcard: list[Handler] = []
        self._queue: asyncio.Queue[Event] = asyncio.Queue()
        self._task: asyncio.Task | None = None
        self._running = False

    def subscribe(self, event_type: EventType | None, handler: Handler) -> None:
        if event_type is None:
            self._wildcard.append(handler)
        else:
            self._subs[event_type].append(handler)

    async def publish(self, event: Event) -> None:
        await self._queue.put(event)

    def publish_nowait(self, event: Event) -> None:
        self._queue.put_nowait(event)

    async def _dispatch(self, event: Event) -> None:
        handlers = list(self._subs.get(event.type, ())) + list(self._wildcard)
        if not handlers:
            return
        results = await asyncio.gather(*(h(event) for h in handlers), return_exceptions=True)
        for r in results:
            if isinstance(r, Exception):
                log.exception(f"Event handler failed for {event.type}: {r}")

    async def _run(self) -> None:
        self._running = True
        while self._running:
            event = await self._queue.get()
            if event.type is EventType.SESSION_END:
                await self._dispatch(event)
                break
            await self._dispatch(event)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        self._running = False
        await self.publish(Event(EventType.SESSION_END))
        if self._task:
            await self._task
            self._task = None
