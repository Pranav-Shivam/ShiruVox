import uuid

from app.voice.session import VoiceSession
from app.voice.types import Event, EventType
from migrations.apply import apply_all


async def test_voice_session_wires_transcript_to_a_reply():
    apply_all()
    session = VoiceSession(user_id=uuid.uuid4().hex[:32])
    await session.start()

    replies = []

    async def on_reply(e: Event):
        replies.append(e.payload["text"])

    session.bus.subscribe(EventType.ASSISTANT_REPLY, on_reply)
    await session.bus.publish(Event(EventType.TRANSCRIPT_FINAL, {"text": "Say hi in one short sentence."}))

    import asyncio
    for _ in range(200):
        if replies:
            break
        await asyncio.sleep(0.1)

    assert replies, "expected VoiceSession's orchestrator to produce a reply"
    await session.shutdown()


async def test_two_sessions_for_different_users_have_independent_memory():
    apply_all()
    session_a = VoiceSession(user_id=uuid.uuid4().hex[:32])
    session_b = VoiceSession(user_id=uuid.uuid4().hex[:32])

    assert session_a.memory.user_id != session_b.memory.user_id
    assert session_a.session_id != session_b.session_id

    await session_a.shutdown()
    await session_b.shutdown()
