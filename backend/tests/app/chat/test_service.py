import uuid

from app.chat.repository import ConversationRepository, MessageRepository
from app.chat.service import ChatService
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from core.db import get_db_client
from migrations.apply import apply_all


def _seed_source_with_chunk(client, user_id: str, text: str) -> str:
    source_id = uuid.uuid4().hex[:32]
    chunk = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=source_id, position=0,
                          page_number=1, text=text)
    ChunkRepository().insert_many(client, [chunk])
    VectorStore(source_id=f"document_{source_id}").add(ids=[chunk.id], documents=[text], metadatas=[{"page_number": 1}])
    return source_id


def test_send_message_streams_and_persists_both_messages():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = _seed_source_with_chunk(client, user_id, "The Eiffel Tower is located in Paris, France.")

    chunks = list(ChatService().send_message(client, user_id, "document", source_id, "Where is the Eiffel Tower?"))

    assert len(chunks) >= 1
    full_reply = "".join(chunks)
    assert len(full_reply) > 0

    conv = ConversationRepository().get_or_create(client, user_id, "document", source_id)
    messages, total = MessageRepository().list_by_conversation(client, conv.id)
    assert total == 2
    assert messages[0].role == "user"
    assert messages[0].content == "Where is the Eiffel Tower?"
    assert messages[1].role == "assistant"
    assert messages[1].content == full_reply
    assert messages[1].status == "ok"


def test_send_message_with_persona_uses_persona_system_prompt():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = _seed_source_with_chunk(client, user_id, "Photosynthesis converts light into chemical energy.")

    list(ChatService().send_message(client, user_id, "document", source_id, "Explain this simply.", persona_id="lucas"))

    conv = ConversationRepository().get_or_create(client, user_id, "document", source_id)
    messages, _ = MessageRepository().list_by_conversation(client, conv.id)
    assistant_message = messages[1]
    assert assistant_message.persona_id == "lucas"
