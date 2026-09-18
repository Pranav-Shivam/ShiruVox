import io
import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.v1.audio.routes import router as audio_router
from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from core.db import get_db_client
from core.security.jwt import create_access_token
from migrations.apply import apply_all

# The audio module is deliberately standalone (see task brief: routes.py must
# not be wired into api/v1/router.py or main.py by this change -- that's done
# separately), so tests mount the router on a throwaway app rather than
# importing the shared `main.app`, at the same path it will live at once wired
# up ("/api/v1/audio").
app = FastAPI()
app.include_router(audio_router, prefix="/api/v1/audio")
client = TestClient(app)


def _auth_header() -> dict:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"audio-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_upload_list_get_and_stream_audio():
    headers = _auth_header()
    files = {"file": ("song.mp3", io.BytesIO(b"fake-mp3-bytes"), "audio/mpeg")}

    upload_response = client.post("/api/v1/audio/", headers=headers, files=files)
    assert upload_response.status_code == 201
    body = upload_response.json()
    assert body["data"]["status"] == "ready"
    audio_id = body["data"]["id"]

    list_response = client.get("/api/v1/audio", headers=headers)
    assert list_response.status_code == 200
    assert any(a["id"] == audio_id for a in list_response.json()["data"])

    get_response = client.get(f"/api/v1/audio/{audio_id}", headers=headers)
    assert get_response.status_code == 200
    assert get_response.json()["data"]["id"] == audio_id

    stream_response = client.get(f"/api/v1/audio/{audio_id}/stream", headers=headers)
    assert stream_response.status_code == 200
    assert stream_response.headers["content-type"] == "audio/mpeg"
    assert stream_response.content == b"fake-mp3-bytes"


def test_upload_rejects_unsupported_format():
    headers = _auth_header()
    files = {"file": ("notes.txt", io.BytesIO(b"just text"), "text/plain")}

    response = client.post("/api/v1/audio/", headers=headers, files=files)

    assert response.status_code == 400


def test_get_nonexistent_audio_returns_404():
    headers = _auth_header()
    response = client.get("/api/v1/audio/not-a-real-id", headers=headers)
    assert response.status_code == 404


def test_cannot_get_or_stream_another_users_audio():
    headers_a = _auth_header()
    headers_b = _auth_header()
    files = {"file": ("song.mp3", io.BytesIO(b"fake-mp3-bytes"), "audio/mpeg")}
    audio_id = client.post("/api/v1/audio/", headers=headers_a, files=files).json()["data"]["id"]

    get_response = client.get(f"/api/v1/audio/{audio_id}", headers=headers_b)
    assert get_response.status_code == 404

    stream_response = client.get(f"/api/v1/audio/{audio_id}/stream", headers=headers_b)
    assert stream_response.status_code == 404


def test_delete_audio():
    headers = _auth_header()
    files = {"file": ("song.mp3", io.BytesIO(b"fake-mp3-bytes"), "audio/mpeg")}
    audio_id = client.post("/api/v1/audio/", headers=headers, files=files).json()["data"]["id"]

    delete_response = client.delete(f"/api/v1/audio/{audio_id}", headers=headers)
    assert delete_response.status_code == 200

    get_response = client.get(f"/api/v1/audio/{audio_id}", headers=headers)
    assert get_response.status_code == 404
