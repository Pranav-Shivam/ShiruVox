from typing import Optional

from chromadb import Documents, EmbeddingFunction, Embeddings
from google import genai
from ollama import Client
from openai import OpenAI

from core.config import get_settings
from core.logging import get_logger

log = get_logger(__name__)

_ollama_client: Optional[Client] = None


def _get_ollama_client() -> Client:
    global _ollama_client
    if _ollama_client is None:
        _ollama_client = Client(host=get_settings().ollama_host)
    return _ollama_client


def reset_ollama_client() -> None:
    global _ollama_client
    _ollama_client = None


class OllamaEmbeddingFunction(EmbeddingFunction):
    def __init__(self, model: str = "nomic-embed-text") -> None:
        self._client = _get_ollama_client()
        self._model = model

    def __call__(self, input: Documents) -> Embeddings:
        response = self._client.embed(model=self._model, input=list(input))
        return response.embeddings


class OpenAIEmbeddingFunction(EmbeddingFunction):
    def __init__(self, api_key: str, model: Optional[str] = None) -> None:
        self._client = OpenAI(api_key=api_key)
        self._model = model or get_settings().embedding_openai_model

    def __call__(self, input: Documents) -> Embeddings:
        response = self._client.embeddings.create(model=self._model, input=list(input))
        return [item.embedding for item in response.data]


class GeminiEmbeddingFunction(EmbeddingFunction):
    def __init__(self, api_key: str, model: Optional[str] = None) -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model or get_settings().embedding_gemini_model

    def __call__(self, input: Documents) -> Embeddings:
        response = self._client.models.embed_content(model=self._model, contents=list(input))
        return [embedding.values for embedding in response.embeddings]


def get_embedding_function() -> EmbeddingFunction:
    """Resolve the app-wide embedding function from settings.embedding_provider.

    This is deliberately NOT per-request/per-conversation: a Chroma collection is
    embedded once at upload time with a single embedding function, so switching
    providers mid-flight would silently break retrieval for already-embedded
    collections (queries embedded with a different model land in a different
    vector space). Anthropic has no embeddings API. Any unsupported provider, or
    a supported one with a missing API key, falls back to Ollama.
    """
    settings = get_settings()
    provider = settings.embedding_provider

    if provider == "openai":
        if settings.openai_api_key:
            return OpenAIEmbeddingFunction(api_key=settings.openai_api_key)
        log.warning("EMBEDDING_PROVIDER=openai but OPENAI_API_KEY is missing; falling back to Ollama embeddings.")
    elif provider == "gemini":
        if settings.gemini_api_key:
            return GeminiEmbeddingFunction(api_key=settings.gemini_api_key)
        log.warning("EMBEDDING_PROVIDER=gemini but GEMINI_API_KEY is missing; falling back to Ollama embeddings.")
    elif provider != "ollama":
        log.warning(f"EMBEDDING_PROVIDER={provider!r} has no embeddings support; falling back to Ollama embeddings.")

    return OllamaEmbeddingFunction(model=settings.embedding_model)
