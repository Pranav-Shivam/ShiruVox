import uuid
from pathlib import Path
from unittest.mock import patch

import pytest

from app.audio.repository import AudioRepository
from app.audio.service import AudioService, AudioStorageMissingError, UnsupportedAudioFormatError
from core.db import get_db_client
from migrations.apply import apply_all


def test_upload_audio_saves_file_and_marks_ready():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]

    audio = AudioService().upload_audio(client, user_id, "song.mp3", b"fake-mp3-bytes")

    assert audio.status == "ready"
    assert audio.storage_path is not None
    assert Path(audio.storage_path).exists()
    assert Path(audio.storage_path).read_bytes() == b"fake-mp3-bytes"

    fetched = AudioRepository().get_by_id(client, audio.id)
    assert fetched.status == "ready"


def test_upload_audio_rejects_unsupported_format():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]

    with pytest.raises(UnsupportedAudioFormatError):
        AudioService().upload_audio(client, user_id, "document.pdf", b"not-audio")


def test_upload_audio_marks_failed_when_write_fails():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]

    with patch("app.audio.service.Path.write_bytes", side_effect=OSError("disk full")):
        audio = AudioService().upload_audio(client, user_id, "song.mp3", b"fake-mp3-bytes")

    assert audio.status == "failed"


def test_get_playable_raises_not_found_for_other_users_track():
    apply_all()
    client = get_db_client()
    owner_id = uuid.uuid4().hex[:32]
    other_id = uuid.uuid4().hex[:32]
    audio = AudioService().upload_audio(client, owner_id, "song.mp3", b"fake-mp3-bytes")

    from core.utils.api_status_mapping import not_found

    with pytest.raises(type(not_found("x"))):
        AudioService().get_playable(client, other_id, audio.id)


def test_get_playable_raises_storage_missing_when_file_absent():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    audio = AudioService().upload_audio(client, user_id, "song.mp3", b"fake-mp3-bytes")
    Path(audio.storage_path).unlink()

    with pytest.raises(AudioStorageMissingError):
        AudioService().get_playable(client, user_id, audio.id)


def test_delete_audio_soft_deletes():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    audio = AudioService().upload_audio(client, user_id, "song.mp3", b"fake-mp3-bytes")

    AudioService().delete_audio(client, user_id, audio.id)

    assert AudioRepository().get_by_id(client, audio.id) is None
