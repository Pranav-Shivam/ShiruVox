import uuid

from fastapi.testclient import TestClient

from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from core.db import get_db_client
from core.security.jwt import create_access_token
from main import app
from migrations.apply import apply_all

client = TestClient(app)


def _auth_header() -> dict:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"yt-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_submit_list_and_get_video():
    headers = _auth_header()

    submit_response = client.post(
        "/api/v1/youtube", headers=headers, json={"url": "https://www.youtube.com/watch?v=jNQXAC9IVRw"}
    )
    assert submit_response.status_code == 201
    video_id = submit_response.json()["data"]["id"]
    assert submit_response.json()["data"]["status"] in ("ready", "failed")

    list_response = client.get("/api/v1/youtube", headers=headers)
    assert any(v["id"] == video_id for v in list_response.json()["data"])

    get_response = client.get(f"/api/v1/youtube/{video_id}", headers=headers)
    assert get_response.status_code == 200


def test_submit_with_malformed_url_returns_failed_status_and_message():
    headers = _auth_header()

    response = client.post(
        "/api/v1/youtube", headers=headers, json={"url": "https://example.com/not-a-video"}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["data"]["status"] == "failed"
    # the envelope message must not contradict the failed outcome with a
    # generic success message.
    assert body["message"] == "Video submitted, but processing failed."


def test_get_nonexistent_video_returns_404():
    headers = _auth_header()
    response = client.get("/api/v1/youtube/not-a-real-id", headers=headers)
    assert response.status_code == 404


def test_get_video_blocks_rejects_unknown_provider_header_with_400_not_500():
    # I2 (final whole-branch review): an unknown X-LLM-Provider must 400 here
    # too, not just on chat routes -- this route inherits the shared
    # get_session_llm_override dependency's validation, so an unknown
    # provider name never reaches a bare, uncaught ValueError deeper in the
    # stack.
    headers = _auth_header()
    headers = {**headers, "X-LLM-Provider": "not-a-real-provider"}

    response = client.get("/api/v1/youtube/whatever-video-id/blocks", headers=headers)

    assert response.status_code == 400


def test_cannot_get_another_users_video():
    headers_a = _auth_header()
    headers_b = _auth_header()
    submit_response = client.post(
        "/api/v1/youtube", headers=headers_a, json={"url": "https://www.youtube.com/watch?v=jNQXAC9IVRw"}
    )
    video_id = submit_response.json()["data"]["id"]

    response = client.get(f"/api/v1/youtube/{video_id}", headers=headers_b)

    assert response.status_code == 404
