from datetime import timedelta

import pytest
from fastapi import HTTPException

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


def test_get_session_llm_override_rejects_unknown_provider():
    # C1 fix: an unknown provider name must 400 here, at the single shared
    # dependency, so every call site (chat, study, youtube, documents)
    # inherits the same validation without a bare ValueError escaping deeper
    # in the stack (e.g. registry._build_provider's else-branch).
    with pytest.raises(HTTPException) as exc_info:
        get_session_llm_override(x_llm_provider="not-a-real-provider", x_llm_api_key="some-key")
    assert exc_info.value.status_code == 400


def test_get_session_llm_override_treats_empty_string_provider_as_not_set():
    # An empty-string header must behave as "not set", not as a falsy-but-
    # present value that could bypass the registry cache or fall back to the
    # server's env key silently.
    result = get_session_llm_override(x_llm_provider="", x_llm_api_key="sk-test")
    assert result == (None, None)


def test_get_session_llm_override_drops_key_when_no_provider_is_set():
    # C1: a session API key must never travel without its paired provider --
    # if no provider header was sent, the key must be dropped too, so it can
    # never be sent to whatever provider a call site falls back to.
    result = get_session_llm_override(x_llm_provider=None, x_llm_api_key="sk-should-not-travel")
    assert result == (None, None)
