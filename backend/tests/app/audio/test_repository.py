import uuid

from app.audio.repository import AudioRepository
from app.audio.schema import AudioSchema
from core.db import get_db_client
from migrations.apply import apply_all


def test_insert_and_get_audio():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    audio = AudioSchema(id=uuid.uuid4().hex[:32], user_id=user_id, filename="track.mp3")

    inserted = AudioRepository().insert(client, audio)
    fetched = AudioRepository().get_by_id(client, inserted.id)

    assert fetched.filename == "track.mp3"
    assert fetched.status == "pending"
    assert fetched.duration_seconds is None


def test_update_status_and_duration():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    audio = AudioSchema(id=uuid.uuid4().hex[:32], user_id=user_id, filename="track.mp3")
    AudioRepository().insert(client, audio)

    AudioRepository().update_status(client, audio.id, "ready", duration_seconds=123.45)
    fetched = AudioRepository().get_by_id(client, audio.id)

    assert fetched.status == "ready"
    assert fetched.duration_seconds == 123.45


def test_update_storage_path():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    audio = AudioSchema(id=uuid.uuid4().hex[:32], user_id=user_id, filename="track.mp3")
    AudioRepository().insert(client, audio)

    AudioRepository().update_storage_path(client, audio.id, "/data/uploads/audio/x.mp3")
    fetched = AudioRepository().get_by_id(client, audio.id)

    assert fetched.storage_path == "/data/uploads/audio/x.mp3"


def test_list_by_user_excludes_other_users():
    apply_all()
    client = get_db_client()
    user_a = uuid.uuid4().hex[:32]
    user_b = uuid.uuid4().hex[:32]
    AudioRepository().insert(client, AudioSchema(id=uuid.uuid4().hex[:32], user_id=user_a, filename="a.mp3"))
    AudioRepository().insert(client, AudioSchema(id=uuid.uuid4().hex[:32], user_id=user_b, filename="b.mp3"))

    results = AudioRepository().list_by_user(client, user_a)

    assert len(results) == 1
    assert results[0].filename == "a.mp3"


def test_soft_delete_excludes_from_get_and_list():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    audio = AudioSchema(id=uuid.uuid4().hex[:32], user_id=user_id, filename="track.mp3")
    AudioRepository().insert(client, audio)

    AudioRepository().soft_delete(client, audio.id)

    assert AudioRepository().get_by_id(client, audio.id) is None
    assert AudioRepository().list_by_user(client, user_id) == []
