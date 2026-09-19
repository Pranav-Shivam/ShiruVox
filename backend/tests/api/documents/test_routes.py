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
    page.insert_text((72, 72), "Mount Everest is the tallest mountain above sea level.")
    return doc.tobytes()


def _auth_header() -> dict:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"doc-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_upload_list_and_get_document():
    headers = _auth_header()
    files = {"file": ("everest.pdf", io.BytesIO(_make_pdf_bytes()), "application/pdf")}

    upload_response = client.post("/api/v1/documents/upload", headers=headers, files=files)
    assert upload_response.status_code == 201
    doc_id = upload_response.json()["data"]["id"]
    assert upload_response.json()["data"]["status"] == "ready"

    list_response = client.get("/api/v1/documents", headers=headers)
    assert any(d["id"] == doc_id for d in list_response.json()["data"])

    get_response = client.get(f"/api/v1/documents/{doc_id}", headers=headers)
    assert get_response.status_code == 200
    assert get_response.json()["data"]["id"] == doc_id


def test_upload_with_unparseable_pdf_returns_failed_status_and_message():
    headers = _auth_header()
    files = {"file": ("corrupt.pdf", io.BytesIO(b"not a real pdf"), "application/pdf")}

    response = client.post("/api/v1/documents/upload", headers=headers, files=files)

    assert response.status_code == 201
    body = response.json()
    assert body["data"]["status"] == "failed"
    # the envelope message must not contradict the failed outcome with a
    # generic success message.
    assert body["message"] == "Document uploaded, but processing failed."


def test_get_nonexistent_document_returns_404():
    headers = _auth_header()
    response = client.get("/api/v1/documents/not-a-real-id", headers=headers)
    assert response.status_code == 404


def test_assign_tag_to_document():
    headers = _auth_header()
    files = {"file": ("everest.pdf", io.BytesIO(_make_pdf_bytes()), "application/pdf")}
    doc_id = client.post("/api/v1/documents/upload", headers=headers, files=files).json()["data"]["id"]

    response = client.post(f"/api/v1/documents/{doc_id}/tags", headers=headers, json={"name": "geography"})

    assert response.status_code == 200
    assert "geography" in response.json()["data"]["tags"]


def test_cannot_get_or_tag_another_users_document():
    headers_a = _auth_header()
    headers_b = _auth_header()
    files = {"file": ("everest.pdf", io.BytesIO(_make_pdf_bytes()), "application/pdf")}
    doc_id = client.post("/api/v1/documents/upload", headers=headers_a, files=files).json()["data"]["id"]

    get_response = client.get(f"/api/v1/documents/{doc_id}", headers=headers_b)
    assert get_response.status_code == 404

    tag_response = client.post(f"/api/v1/documents/{doc_id}/tags", headers=headers_b, json={"name": "geography"})
    assert tag_response.status_code == 404


def test_get_page_image_returns_png():
    headers = _auth_header()
    files = {"file": ("everest.pdf", io.BytesIO(_make_pdf_bytes()), "application/pdf")}
    doc_id = client.post("/api/v1/documents/upload", headers=headers, files=files).json()["data"]["id"]

    response = client.get(f"/api/v1/documents/{doc_id}/pages/1/image", headers=headers)

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_get_page_image_out_of_range_returns_404():
    headers = _auth_header()
    files = {"file": ("everest.pdf", io.BytesIO(_make_pdf_bytes()), "application/pdf")}
    doc_id = client.post("/api/v1/documents/upload", headers=headers, files=files).json()["data"]["id"]

    response = client.get(f"/api/v1/documents/{doc_id}/pages/99/image", headers=headers)

    assert response.status_code == 404


def test_cannot_get_another_users_page_image():
    headers_a = _auth_header()
    headers_b = _auth_header()
    files = {"file": ("everest.pdf", io.BytesIO(_make_pdf_bytes()), "application/pdf")}
    doc_id = client.post("/api/v1/documents/upload", headers=headers_a, files=files).json()["data"]["id"]

    response = client.get(f"/api/v1/documents/{doc_id}/pages/1/image", headers=headers_b)

    assert response.status_code == 404
