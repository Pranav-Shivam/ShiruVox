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


def get_provider(name: str) -> LLMProvider:
    if name in _instances:
        return _instances[name]

    settings = get_settings()
    if name == "openai":
        if not settings.openai_api_key:
            raise LLMError("OpenAI is not configured (OPENAI_API_KEY is missing).")
        provider = OpenAIProvider(api_key=settings.openai_api_key)
    elif name == "anthropic":
        if not settings.anthropic_api_key:
            raise LLMError("Anthropic is not configured (ANTHROPIC_API_KEY is missing).")
        provider = AnthropicProvider(api_key=settings.anthropic_api_key)
    elif name == "gemini":
        if not settings.gemini_api_key:
            raise LLMError("Gemini is not configured (GEMINI_API_KEY is missing).")
        provider = GeminiProvider(api_key=settings.gemini_api_key)
    elif name == "ollama":
        provider = OllamaProvider(host=settings.ollama_host)
    else:
        raise ValueError(f"Unknown LLM provider: {name}")

    _instances[name] = provider
    return provider


def reset_registry() -> None:
    """Clear all cached provider instances. Used for testing to prevent
    stale monkeypatched settings from leaking across test boundaries."""
    global _instances
    _instances.clear()
