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


def _make_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "The mitochondria is the powerhouse of the cell.")
    return doc.tobytes()


def _auth_header() -> dict:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"study-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_get_page_summary_generates_then_caches():
    headers = _auth_header()
    files = {"file": ("bio.pdf", io.BytesIO(_make_pdf_bytes()), "application/pdf")}
    doc_id = client.post("/api/v1/documents/upload", headers=headers, files=files).json()["data"]["id"]

    first = client.get(f"/api/v1/study/{doc_id}/pages/1", headers=headers)
    assert first.status_code == 200
    assert first.json()["data"]["extracted_info"]

    second = client.get(f"/api/v1/study/{doc_id}/pages/1", headers=headers)
    assert second.json()["data"]["extracted_info"] == first.json()["data"]["extracted_info"]


def test_get_page_summary_for_missing_page_returns_404():
    headers = _auth_header()
    files = {"file": ("bio.pdf", io.BytesIO(_make_pdf_bytes()), "application/pdf")}
    doc_id = client.post("/api/v1/documents/upload", headers=headers, files=files).json()["data"]["id"]

    response = client.get(f"/api/v1/study/{doc_id}/pages/999", headers=headers)

    assert response.status_code == 404


def test_get_page_summary_rejects_unknown_provider_header_with_400_not_500():
    # I2 (final whole-branch review): an unknown X-LLM-Provider must 400 here
    # too, not just on chat routes -- this route inherits the shared
    # get_session_llm_override dependency's validation, so an unknown
    # provider name never reaches a bare, uncaught ValueError deeper in the
    # stack.
    headers = _auth_header()
    headers = {**headers, "X-LLM-Provider": "not-a-real-provider"}

    response = client.get("/api/v1/study/whatever-doc-id/pages/1", headers=headers)

    assert response.status_code == 400


def test_cannot_get_page_summary_for_another_users_document():
    headers_a = _auth_header()
    headers_b = _auth_header()
    files = {"file": ("bio.pdf", io.BytesIO(_make_pdf_bytes()), "application/pdf")}
    doc_id = client.post("/api/v1/documents/upload", headers=headers_a, files=files).json()["data"]["id"]

    response = client.get(f"/api/v1/study/{doc_id}/pages/1", headers=headers_b)

    assert response.status_code == 404
