# backend/tests/api/dictation/test_routes.py
#
# This module's router is intentionally NOT wired into api/v1/router.py yet
# (that shared file is edited separately - see the dictation feature's build
# notes). To still exercise the real HTTP layer (auth dependency, request
# validation, ApiResponse envelope) without touching that shared file, these
# tests mount the dictation router on a throwaway FastAPI app instead of
# importing `main.app`.
import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.v1.dictation.routes import router as dictation_router
from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from core.db import get_db_client
from core.security.jwt import create_access_token
from migrations.apply import apply_all

app = FastAPI()
app.include_router(dictation_router, prefix="/api/v1/dictation")
client = TestClient(app)


def _auth_header() -> dict:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"dictation-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_clean_text_endpoint_returns_cleaned_text():
    headers = _auth_header()

    response = client.post(
        "/api/v1/dictation/",
        headers=headers,
        json={"text": "um so uh this is a test transcript", "provider": "ollama"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["cleaned_text"].strip() != ""


def test_clean_text_endpoint_requires_auth():
    response = client.post(
        "/api/v1/dictation/", json={"text": "hello there", "provider": "ollama"}
    )

    assert response.status_code == 422  # missing required Authorization header


def test_clean_text_endpoint_rejects_unknown_provider():
    headers = _auth_header()

    response = client.post(
        "/api/v1/dictation/", headers=headers, json={"text": "hello there", "provider": "not-a-real-provider"}
    )

    assert response.status_code == 400
