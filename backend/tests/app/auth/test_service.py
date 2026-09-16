import uuid

import pytest

from app.auth.service import UserService
from core.db import get_db_client
from core.security import decode_access_token
from migrations.apply import apply_all


def test_register_creates_a_user():
    apply_all()
    client = get_db_client()
    service = UserService()
    email = f"user-{uuid.uuid4().hex}@example.com"

    user = service.register(client, email, "test-password")

    assert user.email == email
    assert user.password_hash != "test-password"


def test_register_rejects_duplicate_email():
    apply_all()
    client = get_db_client()
    service = UserService()
    email = f"user-{uuid.uuid4().hex}@example.com"
    service.register(client, email, "test-password")

    with pytest.raises(ValueError):
        service.register(client, email, "another-password")


def test_login_returns_valid_jwt_for_correct_password():
    apply_all()
    client = get_db_client()
    service = UserService()
    email = f"user-{uuid.uuid4().hex}@example.com"
    registered = service.register(client, email, "test-password")

    token = service.login(client, email, "test-password")

    assert token is not None
    payload = decode_access_token(token)
    assert payload["sub"] == registered.id


def test_login_returns_none_for_wrong_password():
    apply_all()
    client = get_db_client()
    service = UserService()
    email = f"user-{uuid.uuid4().hex}@example.com"
    service.register(client, email, "test-password")

    assert service.login(client, email, "wrong-password") is None


def test_get_current_user_returns_registered_user():
    apply_all()
    client = get_db_client()
    service = UserService()
    email = f"user-{uuid.uuid4().hex}@example.com"
    registered = service.register(client, email, "test-password")

    found = service.get_current_user(client, registered.id)

    assert found is not None
    assert found.email == email
