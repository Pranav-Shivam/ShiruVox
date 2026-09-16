import os
from pathlib import Path

import pytest

if not (Path(__file__).parent / ".env").exists():
    os.environ.setdefault("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/shiruvox")
    os.environ.setdefault("JWT_SECRET", "dev-secret-change-me")


@pytest.fixture(autouse=True)
def _reset_settings_cache():
    yield
    from core.config import get_settings
    get_settings.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def _cleanup_users_table():
    yield
    from core.db import get_db_client
    client = get_db_client()
    cols, rows = client.fetch("SELECT to_regclass('public.users')", ())
    if rows and rows[0][0] is not None:
        client.execute("TRUNCATE TABLE public.users")
