import uuid

from fastapi.testclient import TestClient

from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from core.db import get_db_client
from core.security.jwt import create_access_token
from main import app
from migrations.apply import apply_all

client = TestClient(app)


def _auth_header() -> tuple[dict, str]:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"export-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}, user.id


def _seed_source(user_id: str) -> str:
    db = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    DocumentRepository().insert(
        db, DocumentSchema(id=source_id, user_id=user_id, title="doc", filename="f.pdf", status="ready", page_count=1)
    )
    chunk = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=source_id, position=0,
                          page_number=1, text="Water boils at 100 degrees Celsius at sea level.")
    ChunkRepository().insert_many(db, [chunk])
    VectorStore(source_id=f"document_{source_id}").add(ids=[chunk.id], documents=[chunk.text], metadatas=[{"page_number": 1}])
    return source_id


def test_export_returns_markdown_with_conversation_content():
    headers, user_id = _auth_header()
    source_id = _seed_source(user_id)

    with client.stream("POST", f"/api/v1/chat/document/{source_id}/messages", headers=headers,
                        json={"content": "At what temperature does water boil?"}) as response:
        list(response.iter_text())

    conv_id = client.get("/api/v1/chat/conversations", headers=headers).json()["data"][0]["id"]

    response = client.get(f"/api/v1/chat/conversations/{conv_id}/export", headers=headers)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert "At what temperature does water boil?" in response.text
    assert "**User:**" in response.text


def test_cannot_export_another_users_conversation():
    headers_a, user_a_id = _auth_header()
    headers_b, _ = _auth_header()
    source_id = _seed_source(user_a_id)
    with client.stream("POST", f"/api/v1/chat/document/{source_id}/messages", headers=headers_a,
                        json={"content": "hi"}) as response:
        list(response.iter_text())
    conv_id = client.get("/api/v1/chat/conversations", headers=headers_a).json()["data"][0]["id"]

    response = client.get(f"/api/v1/chat/conversations/{conv_id}/export", headers=headers_b)

    assert response.status_code == 404
