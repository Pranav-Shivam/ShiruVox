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
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"notes-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_get_creates_empty_note_then_update_persists():
    headers = _auth_header()
    source_id = uuid.uuid4().hex[:32]

    first = client.get(f"/api/v1/notes/document/{source_id}", headers=headers)
    assert first.status_code == 200
    assert first.json()["data"]["content"] == ""

    update = client.put(f"/api/v1/notes/document/{source_id}", headers=headers, json={"content": "notes go here"})
    assert update.status_code == 200

    second = client.get(f"/api/v1/notes/document/{source_id}", headers=headers)
    assert second.json()["data"]["content"] == "notes go here"


def test_notes_are_isolated_per_user():
    headers_a = _auth_header()
    headers_b = _auth_header()
    source_id = uuid.uuid4().hex[:32]

    client.put(f"/api/v1/notes/document/{source_id}", headers=headers_a, json={"content": "A's private notes"})

    b_note = client.get(f"/api/v1/notes/document/{source_id}", headers=headers_b)

    assert b_note.json()["data"]["content"] == ""
