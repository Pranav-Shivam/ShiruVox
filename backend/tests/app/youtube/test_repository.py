import uuid

from app.youtube.repository import VideoRepository
from app.youtube.schema import VideoSchema
from core.db import get_db_client
from migrations.apply import apply_all


def test_insert_and_get_video():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    video = VideoSchema(id=uuid.uuid4().hex[:32], user_id=user_id, url="https://youtu.be/dQw4w9WgXcQ", video_id="dQw4w9WgXcQ")

    inserted = VideoRepository().insert(client, video)
    fetched = VideoRepository().get_by_id(client, inserted.id)

    assert fetched.video_id == "dQw4w9WgXcQ"
    assert fetched.status == "pending"


def test_update_status():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    video = VideoSchema(id=uuid.uuid4().hex[:32], user_id=user_id, url="https://youtu.be/dQw4w9WgXcQ", video_id="dQw4w9WgXcQ")
    VideoRepository().insert(client, video)

    VideoRepository().update_status(client, video.id, "ready", title="Never Gonna Give You Up")

    fetched = VideoRepository().get_by_id(client, video.id)
    assert fetched.status == "ready"
    assert fetched.title == "Never Gonna Give You Up"
