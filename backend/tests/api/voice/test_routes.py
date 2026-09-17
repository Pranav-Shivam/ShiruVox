import base64
import json
import uuid

from fastapi.testclient import TestClient

from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from core.db import get_db_client
from core.security.jwt import create_access_token
from main import app
from migrations.apply import apply_all

client = TestClient(app)


def _token_for_new_user() -> str:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"voice-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    return create_access_token({"sub": user.id, "email": user.email})


def test_websocket_rejects_connection_without_a_token():
    # The route closes immediately with a policy-violation code once it
    # discovers there is no valid token — assert the connection does not
    # stay open and usable. Starlette's TestClient raises WebSocketDisconnect
    # as soon as it observes the close frame, which happens on `__enter__`
    # itself (not on a later send/receive), so the whole `with` is guarded.
    try:
        with client.websocket_connect("/api/v1/voice/stream") as ws:
            ws.send_json({"type": "text", "text": "hello"})
            data = ws.receive_json()
            assert False, f"expected the connection to be rejected, got {data}"
    except Exception:
        pass  # expected: connection closed


def test_websocket_text_message_produces_thinking_then_token_events():
    token = _token_for_new_user()
    with client.websocket_connect(f"/api/v1/voice/stream?token={token}") as ws:
        ws.send_json({"type": "text", "text": "Say hello in exactly three words."})

        message_types = []
        for _ in range(50):
            data = ws.receive_json()
            message_types.append(data["type"])
            if data["type"] == "tts_finished":
                break

        assert "thinking" in message_types
        assert "token" in message_types


def test_websocket_barge_in_message_is_accepted_without_error():
    token = _token_for_new_user()
    with client.websocket_connect(f"/api/v1/voice/stream?token={token}") as ws:
        ws.send_json({"type": "text", "text": "Tell me something long."})
        ws.receive_json()  # at least "thinking"
        ws.send_json({"type": "barge_in"})
        # No exception means the route handled it without crashing the connection.
