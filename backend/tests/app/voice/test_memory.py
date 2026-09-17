import uuid

from app.voice.memory import MemoryManager
from app.voice.types import Role, Turn
from core.db import get_db_client
from migrations.apply import apply_all


def test_salience_short_message_is_low():
    assert MemoryManager._salience(Turn(Role.USER, "ok")) < 0.1


def test_salience_durable_statement_is_high():
    s = MemoryManager._salience(
        Turn(Role.USER, "Please remember my name is Pranav and I work on important projects.")
    )
    assert s > 0.3


async def test_add_turn_persists_to_short_term_and_postgres():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    manager = MemoryManager(user_id=user_id, session_id=uuid.uuid4().hex[:32])

    await manager.add_turn(client, Turn(Role.USER, "Hello there, this is a real test turn."))

    assert len(manager.stm.recent()) == 1
    cols, rows = client.fetch(
        "SELECT content FROM public.shiruvox_voice_turns WHERE user_id = %s", [user_id]
    )
    assert len(rows) == 1
    assert rows[0][cols.index("content")] == "Hello there, this is a real test turn."


async def test_build_context_includes_system_prompt_and_recent_turns():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    manager = MemoryManager(user_id=user_id, session_id=uuid.uuid4().hex[:32])
    await manager.add_turn(client, Turn(Role.USER, "What's the capital of France?"))

    messages = await manager.build_context(client, "What's the capital of France?", "You are Shiru.")

    assert messages[0].role == "system"
    assert "Shiru" in messages[0].content
    assert any(m.role == "user" and "capital of France" in m.content for m in messages)


async def test_high_salience_turn_is_recallable_from_long_term_memory():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    manager = MemoryManager(user_id=user_id, session_id=uuid.uuid4().hex[:32])
    salient_text = "Please remember my project deadline is next Friday, it's very important."

    await manager.add_turn(client, Turn(Role.USER, salient_text))
    recalled = await manager.ltm.recall("When is the project deadline?")

    assert any("deadline" in text for text in recalled)
