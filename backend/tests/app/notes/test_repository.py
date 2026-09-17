import uuid

from app.notes.repository import NoteRepository
from core.db import get_db_client
from migrations.apply import apply_all


def test_get_or_create_returns_empty_content_first_time():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = uuid.uuid4().hex[:32]

    note = NoteRepository().get_or_create(client, user_id, "document", source_id)

    assert note.content == ""


def test_get_or_create_is_idempotent():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = uuid.uuid4().hex[:32]

    first = NoteRepository().get_or_create(client, user_id, "document", source_id)
    second = NoteRepository().get_or_create(client, user_id, "document", source_id)

    assert first.id == second.id


def test_update_content_persists():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    source_id = uuid.uuid4().hex[:32]
    note = NoteRepository().get_or_create(client, user_id, "document", source_id)

    NoteRepository().update_content(client, note.id, "My study notes here.")

    fetched = NoteRepository().get_or_create(client, user_id, "document", source_id)
    assert fetched.content == "My study notes here."
