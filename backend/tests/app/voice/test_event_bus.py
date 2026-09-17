import asyncio

from app.voice.event_bus import EventBus
from app.voice.types import Event, EventType


async def test_event_bus_dispatches_to_subscriber():
    bus = EventBus()
    bus.start()
    seen = []

    async def handler(e: Event):
        seen.append(e.type)

    bus.subscribe(EventType.TRANSCRIPT_FINAL, handler)
    await bus.publish(Event(EventType.TRANSCRIPT_FINAL, {"text": "hi"}))
    await asyncio.sleep(0.05)
    await bus.stop()

    assert EventType.TRANSCRIPT_FINAL in seen


async def test_event_bus_isolates_handler_errors():
    bus = EventBus()
    bus.start()
    good = []

    async def bad(_):
        raise RuntimeError("boom")

    async def good_handler(_):
        good.append(1)

    bus.subscribe(EventType.WAKE_DETECTED, bad)
    bus.subscribe(EventType.WAKE_DETECTED, good_handler)
    await bus.publish(Event(EventType.WAKE_DETECTED))
    await asyncio.sleep(0.05)
    await bus.stop()

    assert good == [1]


async def test_wildcard_subscriber_sees_every_event():
    bus = EventBus()
    bus.start()
    seen = []

    async def wildcard(e: Event):
        seen.append(e.type)

    bus.subscribe(None, wildcard)
    await bus.publish(Event(EventType.ERROR, {"error": "x"}))
    await asyncio.sleep(0.05)
    await bus.stop()

    assert EventType.ERROR in seen
