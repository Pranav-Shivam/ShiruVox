from core.config import get_settings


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


def test_settings_has_phase1_defaults(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.delenv("SHIRUVOX_OLLAMA_HOST", raising=False)
    monkeypatch.delenv("CHROMA_PERSIST_DIR", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    get_settings.cache_clear()

    settings = get_settings()

    assert settings.openai_api_key is None
    assert settings.anthropic_api_key is None
    assert settings.gemini_api_key is None
    assert settings.ollama_host == "http://localhost:11434"
    assert settings.chroma_persist_dir == "./data/chroma"
