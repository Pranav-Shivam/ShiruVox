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
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"sys-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def test_ollama_recommendation_returns_a_model_name():
    headers = _auth_header()
    response = client.get("/api/v1/system/ollama-recommendation", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["data"]["model"] in {"qwen2.5:32b", "qwen2.5:14b", "phi4-mini:3.8b"}
