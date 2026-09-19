import json
import uuid

from fastapi.testclient import TestClient

from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from core.db import get_db_client
from core.security.jwt import create_access_token
from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from main import app
from migrations.apply import apply_all

client = TestClient(app)


def _auth_header() -> tuple[dict, str]:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"chat-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}, user.id


def _seed_source(user_id: str) -> str:
    # NOTE: the source must be a real, owned Document row — not just a bare chunk —
    # because send_message/dual_learner now call _assert_owns_source() before
    # streaming (the ownership-check fix for the bug class Plan 2a's review found).
    # A source_id with no owning Document/Video row is indistinguishable from "not
    # mine" and correctly 404s, so this fixture must seed ownership, not skip it.
    db = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    DocumentRepository().insert(
        db, DocumentSchema(id=source_id, user_id=user_id, title="doc", filename="f.pdf", status="ready", page_count=1)
    )
    chunk = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=source_id, position=0,
                          page_number=1, text="The capital of France is Paris.")
    ChunkRepository().insert_many(db, [chunk])
    VectorStore(source_id=f"document_{source_id}").add(ids=[chunk.id], documents=[chunk.text], metadatas=[{"page_number": 1}])
    return source_id


def test_send_message_streams_sse_and_appears_in_history():
    headers, user_id = _auth_header()
    source_id = _seed_source(user_id)

    with client.stream("POST", f"/api/v1/chat/document/{source_id}/messages", headers=headers,
                        json={"content": "What is the capital of France?"}) as response:
        assert response.status_code == 200
        body = "".join(response.iter_text())
    assert len(body) > 0

    conversations = client.get("/api/v1/chat/conversations", headers=headers).json()["data"]
    assert len(conversations) == 1
    conv_id = conversations[0]["id"]

    history = client.get(f"/api/v1/chat/conversations/{conv_id}/messages", headers=headers).json()["data"]
    assert history["total"] == 2
    assert history["items"][0]["role"] == "user"
    assert history["items"][1]["role"] == "assistant"


def test_cannot_view_another_users_conversation_messages():
    headers_a, user_a_id = _auth_header()
    headers_b, _ = _auth_header()
    source_id = _seed_source(user_a_id)
    with client.stream("POST", f"/api/v1/chat/document/{source_id}/messages", headers=headers_a,
                        json={"content": "hello"}) as response:
        list(response.iter_text())

    conv_id = client.get("/api/v1/chat/conversations", headers=headers_a).json()["data"][0]["id"]

    response = client.get(f"/api/v1/chat/conversations/{conv_id}/messages", headers=headers_b)

    assert response.status_code == 404


def _authed_user() -> tuple[dict, str]:
    """Like _auth_header(), but also returns the created user's id directly
    (needed to seed a document owned by a SPECIFIC user for ownership tests)."""
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"chat-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}, user.id


def test_send_message_with_session_header_overrides_body_provider(monkeypatch):
    monkeypatch.setenv("OLLAMA_API_KEY_UNUSED", "n/a")  # no-op, keeps monkeypatch import used if needed
    headers, user_id = _auth_header()
    source_id = _seed_source(user_id)

    captured = {}
    from app.llm.registry import get_provider as real_get_provider
    import app.chat.service as chat_service_module

    def fake_get_provider(name, api_key=None):
        captured["name"] = name
        captured["api_key"] = api_key
        return real_get_provider("ollama")

    monkeypatch.setattr(chat_service_module, "get_provider", fake_get_provider)

    response = client.post(
        f"/api/v1/chat/document/{source_id}/messages",
        headers={**headers, "X-LLM-Provider": "ollama", "X-LLM-Api-Key": "unused-for-ollama"},
        json={"content": "Where is the capital of France?", "provider": "openai"},
    )

    assert response.status_code == 200
    assert captured["name"] == "ollama"  # header override won, not the body's "openai"


def test_cannot_send_message_against_another_users_document():
    # Direct regression test for the exact bug class Plan 2a's final review found
    # repeatedly: an authenticated route with a source id in the URL that never
    # checks the source belongs to the caller. User B must not be able to chat
    # against (and thereby read retrieved content from) user A's document.
    from app.documents.repository import DocumentRepository
    from app.documents.schema import DocumentSchema

    headers_a, user_a_id = _authed_user()
    headers_b, _ = _authed_user()
    db = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    DocumentRepository().insert(
        db, DocumentSchema(id=source_id, user_id=user_a_id, title="doc", filename="f.pdf", status="ready", page_count=1)
    )

    response = client.post(f"/api/v1/chat/document/{source_id}/messages", headers=headers_b,
                            json={"content": "hello"})

    assert response.status_code == 404
