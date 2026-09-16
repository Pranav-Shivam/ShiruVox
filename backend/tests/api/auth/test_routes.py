import uuid

from fastapi.testclient import TestClient

from main import app
from migrations.apply import apply_all

client = TestClient(app)


def test_register_returns_201_with_user():
    apply_all()
    email = f"user-{uuid.uuid4().hex}@example.com"

    response = client.post("/api/v1/auth/register", json={"email": email, "password": "test-password"})

    assert response.status_code == 201
    body = response.json()
    assert body["data"]["email"] == email
    assert "password" not in body["data"]
    assert "password_hash" not in body["data"]


def test_register_rejects_duplicate_email():
    apply_all()
    email = f"user-{uuid.uuid4().hex}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "password": "test-password"})

    response = client.post("/api/v1/auth/register", json={"email": email, "password": "test-password"})

    assert response.status_code == 400


def test_login_then_me_round_trip():
    apply_all()
    email = f"user-{uuid.uuid4().hex}@example.com"
    client.post("/api/v1/auth/register", json={"email": email, "password": "test-password"})

    login_response = client.post("/api/v1/auth/login", json={"email": email, "password": "test-password"})
    assert login_response.status_code == 200
    token = login_response.json()["data"]["access_token"]

    me_response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert me_response.status_code == 200
    me_data = me_response.json()["data"]
    assert me_data["email"] == email
    assert "password" not in me_data
    assert "password_hash" not in me_data


def test_me_without_token_returns_400():
    response = client.get("/api/v1/auth/me")

    assert response.status_code in (400, 422)
