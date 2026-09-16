import uuid

from app.chat.repository import ConversationRepository, MessageRepository
from app.chat.schema import MessageSchema
from core.db import get_db_client
from migrations.apply import apply_all


def test_get_or_create_is_idempotent_per_source():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = uuid.uuid4().hex[:32]

    first = ConversationRepository().get_or_create(client, user_id, "document", source_id)
    second = ConversationRepository().get_or_create(client, user_id, "document", source_id)

    assert first.id == second.id


def test_get_or_create_scopes_by_user():
    apply_all()
    client = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    user_a = uuid.uuid4().hex[:32]
    user_b = uuid.uuid4().hex[:32]

    conv_a = ConversationRepository().get_or_create(client, user_a, "document", source_id)
    conv_b = ConversationRepository().get_or_create(client, user_b, "document", source_id)

    assert conv_a.id != conv_b.id


def test_insert_and_list_messages_paginated():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = uuid.uuid4().hex[:32]
    conv = ConversationRepository().get_or_create(client, user_id, "document", source_id)

    for i in range(3):
        MessageRepository().insert(
            client, MessageSchema(id=uuid.uuid4().hex[:32], conversation_id=conv.id, role="user", content=f"msg {i}")
        )

    items, total = MessageRepository().list_by_conversation(client, conv.id, page=1, page_size=2)

    assert total == 3
    assert len(items) == 2
    assert items[0].content == "msg 0"


def test_insert_message_with_citations_round_trips():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = uuid.uuid4().hex[:32]
    conv = ConversationRepository().get_or_create(client, user_id, "document", source_id)
    citations = [{"chunk_id": "abc123", "page_number": 2}]

    MessageRepository().insert(
        client, MessageSchema(id=uuid.uuid4().hex[:32], conversation_id=conv.id, role="assistant",
                                content="answer", citations=citations)
    )

    items, _ = MessageRepository().list_by_conversation(client, conv.id, page=1, page_size=10)

    assert items[0].citations == citations
