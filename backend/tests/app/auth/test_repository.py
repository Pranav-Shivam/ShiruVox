import uuid

from app.auth.helper import generate_id, hash_password
from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from core.db import get_db_client
from migrations.apply import apply_all


def _make_user(email: str) -> UserSchema:
    return UserSchema(
        id=generate_id(),
        email=email,
        password_hash=hash_password("test-password"),
        created_by="test",
        updated_by="test",
    )


def test_insert_and_get_by_id_round_trip():
    apply_all()
    client = get_db_client()
    repo = UserRepository()
    email = f"user-{uuid.uuid4().hex}@example.com"

    inserted = repo.insert(client, _make_user(email))
    fetched = repo.get_by_id(client, inserted.id)

    assert fetched is not None
    assert fetched.id == inserted.id
    assert fetched.email == email
    assert fetched.created_at is not None


def test_get_by_email_finds_inserted_user():
    apply_all()
    client = get_db_client()
    repo = UserRepository()
    email = f"user-{uuid.uuid4().hex}@example.com"
    repo.insert(client, _make_user(email))

    found = repo.get_by_email(client, email)

    assert found is not None
    assert found.email == email


def test_get_by_email_returns_none_for_unknown():
    apply_all()
    client = get_db_client()
    repo = UserRepository()

    assert repo.get_by_email(client, "nobody-here@example.com") is None
