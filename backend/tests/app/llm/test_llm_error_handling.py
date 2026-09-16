import pytest

from app.llm.base import ChatMessage, LLMError
from app.llm.ollama_provider import OllamaProvider
from app.llm.registry import get_provider
from core.config import get_settings


def test_registry_raises_llm_error_when_openai_key_missing(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    get_settings.cache_clear()
    with pytest.raises(LLMError):
        get_provider("openai")
    get_settings.cache_clear()


def test_registry_raises_llm_error_when_gemini_key_missing(monkeypatch):
    # Regression for I7: gemini's own construction used to raise a bare
    # ValueError, colliding with the registry's "unknown provider" ValueError.
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    get_settings.cache_clear()
    with pytest.raises(LLMError):
        get_provider("gemini")
    get_settings.cache_clear()


def test_registry_raises_value_error_for_unknown_provider_name():
    with pytest.raises(ValueError):
        get_provider("not-a-real-provider")


def test_registry_caches_provider_instances():
    first = get_provider("ollama")
    second = get_provider("ollama")
    assert first is second


def test_ollama_provider_wraps_sdk_error_as_llm_error():
    provider = OllamaProvider(host=get_settings().ollama_host)
    with pytest.raises(LLMError):
        provider.complete([ChatMessage(role="user", content="hi")], model="definitely-not-a-real-model-xyz")


def test_ensure_text_rejects_none_and_empty():
    from app.llm.base import _ensure_text
    with pytest.raises(LLMError):
        _ensure_text(None)
    with pytest.raises(LLMError):
        _ensure_text("")
    assert _ensure_text("hello") == "hello"
