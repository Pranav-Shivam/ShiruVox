import os

from core.settings import get_settings


def test_settings_loads_database_url_from_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    get_settings.cache_clear()

    settings = get_settings()

    assert settings.database_url == "postgresql://user:pass@localhost:5432/shiruvox"
    assert settings.jwt_algorithm == "HS256"
    assert settings.api_v1_prefix == "/api/v1"


def test_settings_is_cached(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    get_settings.cache_clear()

    assert get_settings() is get_settings()
