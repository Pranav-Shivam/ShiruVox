from typing import Optional

from app.llm.anthropic_provider import AnthropicProvider
from app.llm.base import LLMError, LLMProvider
from app.llm.gemini_provider import GeminiProvider
from app.llm.ollama_provider import OllamaProvider
from app.llm.openai_provider import OpenAIProvider
from core.config import get_settings

_instances: dict[str, LLMProvider] = {}

VALID_PROVIDERS = {"openai", "anthropic", "gemini", "ollama"}


def resolve_provider_name(provider: Optional[str]) -> str:
    """Validate a caller-supplied provider name, falling back to the configured
    default when omitted. Raises LLMError (not an HTTP error) on an unknown
    value - callers at the API boundary should catch this and translate it to
    a 400 (see api/v1/chat/routes.py's usage for the pattern)."""
    if provider is None:
        return get_settings().llm_default_provider
    if provider not in VALID_PROVIDERS:
        raise LLMError(f"Unknown LLM provider: {provider}")
    return provider


def get_provider(name: str, api_key: Optional[str] = None) -> LLMProvider:
    if api_key is not None:
        return _build_provider(name, api_key)

    if name in _instances:
        return _instances[name]

    provider = _build_provider(name, api_key=None)
    _instances[name] = provider
    return provider


def _build_provider(name: str, api_key: Optional[str]) -> LLMProvider:
    settings = get_settings()
    if name == "openai":
        key = api_key or settings.openai_api_key
        if not key:
            raise LLMError("OpenAI is not configured (OPENAI_API_KEY is missing).")
        return OpenAIProvider(api_key=key)
    elif name == "anthropic":
        key = api_key or settings.anthropic_api_key
        if not key:
            raise LLMError("Anthropic is not configured (ANTHROPIC_API_KEY is missing).")
        return AnthropicProvider(api_key=key)
    elif name == "gemini":
        key = api_key or settings.gemini_api_key
        if not key:
            raise LLMError("Gemini is not configured (GEMINI_API_KEY is missing).")
        return GeminiProvider(api_key=key)
    elif name == "ollama":
        return OllamaProvider(host=settings.ollama_host)
    else:
        raise ValueError(f"Unknown LLM provider: {name}")


def reset_registry() -> None:
    """Clear all cached provider instances. Used for testing to prevent
    stale monkeypatched settings from leaking across test boundaries."""
    global _instances
    _instances.clear()
