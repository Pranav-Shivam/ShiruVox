import io
import uuid

import pymupdf
from fastapi.testclient import TestClient

from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from core.db import get_db_client
from core.security.jwt import create_access_token
from main import app
from migrations.apply import apply_all

client = TestClient(app)


def _make_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    return doc.tobytes()


def _auth_header() -> dict:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"search-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_global_search_returns_hit_from_uploaded_document():
    headers = _auth_header()
    files = {"file": ("volcano.pdf", io.BytesIO(_make_pdf_bytes("A volcano is an opening in the Earth's crust.")), "application/pdf")}
    client.post("/api/v1/documents/upload", headers=headers, files=files)

    response = client.post("/api/v1/search", headers=headers, json={"query": "opening in the Earth's crust"})

    assert response.status_code == 200
    hits = response.json()["data"]["hits"]
    assert any("volcano" in h["text"].lower() for h in hits)
