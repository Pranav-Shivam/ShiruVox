from app.llm.anthropic_provider import AnthropicProvider
from app.llm.base import LLMProvider
from app.llm.gemini_provider import GeminiProvider
from app.llm.ollama_provider import OllamaProvider
from app.llm.openai_provider import OpenAIProvider
from core.config import get_settings


def get_provider(name: str) -> LLMProvider:
    settings = get_settings()
    if name == "openai":
        return OpenAIProvider(api_key=settings.openai_api_key)
    if name == "anthropic":
        return AnthropicProvider(api_key=settings.anthropic_api_key)
    if name == "gemini":
        return GeminiProvider(api_key=settings.gemini_api_key)
    if name == "ollama":
        return OllamaProvider(host=settings.ollama_host)
    raise ValueError(f"Unknown LLM provider: {name}")
