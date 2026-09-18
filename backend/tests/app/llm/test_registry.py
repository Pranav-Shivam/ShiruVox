import pytest

from app.llm.anthropic_provider import AnthropicProvider
from app.llm.gemini_provider import GeminiProvider
from app.llm.ollama_provider import OllamaProvider
from app.llm.openai_provider import OpenAIProvider
from app.llm.registry import get_provider


def test_get_provider_ollama_needs_no_key(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from core.config import get_settings
    get_settings.cache_clear()

    provider = get_provider("ollama")

    assert isinstance(provider, OllamaProvider)


def test_get_provider_returns_correct_types(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-fake")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-fake")
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    from core.config import get_settings
    get_settings.cache_clear()

    assert isinstance(get_provider("openai"), OpenAIProvider)
    assert isinstance(get_provider("anthropic"), AnthropicProvider)
    assert isinstance(get_provider("gemini"), GeminiProvider)


def test_get_provider_raises_on_unknown_name(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from core.config import get_settings
    get_settings.cache_clear()

    with pytest.raises(ValueError):
        get_provider("not-a-real-provider")


def test_get_provider_with_api_key_bypasses_cache(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from core.config import get_settings
    get_settings.cache_clear()

    first = get_provider("openai", api_key="sk-user-one")
    second = get_provider("openai", api_key="sk-user-two")

    assert isinstance(first, OpenAIProvider)
    assert first is not second


def test_get_provider_with_api_key_does_not_require_env_key(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    from core.config import get_settings
    get_settings.cache_clear()

    provider = get_provider("openai", api_key="sk-user-supplied")

    assert isinstance(provider, OpenAIProvider)


def test_get_provider_without_api_key_still_cached(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/shiruvox")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    from core.config import get_settings
    get_settings.cache_clear()

    first = get_provider("ollama")
    second = get_provider("ollama")

    assert first is second
