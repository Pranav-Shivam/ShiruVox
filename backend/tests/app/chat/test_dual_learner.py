import uuid

from app.chat.repository import ConversationRepository, MessageRepository
from app.chat.service import ChatService
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from core.db import get_db_client
from migrations.apply import apply_all


def _seed_source_with_chunk(client, text: str) -> str:
    source_id = uuid.uuid4().hex[:32]
    chunk = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=source_id, position=0,
                          page_number=1, text=text)
    ChunkRepository().insert_many(client, [chunk])
    VectorStore(source_id=f"document_{source_id}").add(ids=[chunk.id], documents=[text], metadatas=[{"page_number": 1}])
    return source_id


def test_dual_learner_turn_streams_both_personas_and_persists_both_messages():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = _seed_source_with_chunk(client, "The mitochondria is the powerhouse of the cell.")

    events = list(ChatService().dual_learner_turn(client, user_id, "document", source_id, user_message="What is a mitochondria?"))

    personas_seen = {persona for persona, _ in events}
    assert personas_seen == {"lucas", "marcus"}

    conv = ConversationRepository().get_or_create(client, user_id, "document", source_id)
    messages, total = MessageRepository().list_by_conversation(client, conv.id, page=1, page_size=10)
    roles_and_personas = [(m.role, m.persona_id) for m in messages]
    assert ("user", None) in roles_and_personas
    assert ("assistant", "lucas") in roles_and_personas
    assert ("assistant", "marcus") in roles_and_personas
