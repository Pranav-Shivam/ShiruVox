from datetime import timedelta

from core.security import create_access_token, decode_access_token
from core.security.dependencies import get_session_llm_override


def test_create_and_decode_round_trip(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from core.config import get_settings
    get_settings.cache_clear()

    token = create_access_token({"sub": "user-123"})
    payload = decode_access_token(token)

    assert payload["sub"] == "user-123"


def test_decode_rejects_tampered_token(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from core.config import get_settings
    get_settings.cache_clear()

    token = create_access_token({"sub": "user-123"})
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")

    assert decode_access_token(tampered) is None


def test_decode_rejects_expired_token(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from core.config import get_settings
    get_settings.cache_clear()

    token = create_access_token({"sub": "user-123"}, expires_delta=timedelta(seconds=-1))

    assert decode_access_token(token) is None


def test_get_session_llm_override_reads_headers_when_present():
    result = get_session_llm_override(x_llm_provider="anthropic", x_llm_api_key="sk-ant-123")
    assert result == ("anthropic", "sk-ant-123")


def test_get_session_llm_override_defaults_to_none():
    result = get_session_llm_override(x_llm_provider=None, x_llm_api_key=None)
    assert result == (None, None)
