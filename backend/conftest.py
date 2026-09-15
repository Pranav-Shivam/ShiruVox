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
