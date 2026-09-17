from core.db import get_db_client
from migrations.apply import apply_all


def test_apply_all_creates_users_table():
    apply_all()

    client = get_db_client()
    cols, rows = client.fetch(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'shiruvox_users'"
    )
    column_names = {row[0] for row in rows}

    assert "id" in column_names
    assert "email" in column_names
    assert "password_hash" in column_names
    assert "deleted_at" in column_names


def test_apply_all_is_idempotent():
    apply_all()
    apply_all()  # must not raise

    client = get_db_client()
    _, rows = client.fetch(
        "SELECT filename FROM public.shiruvox_migrations WHERE filename = %s", ["0001_create_users.sql"]
    )
    assert len(rows) == 1
