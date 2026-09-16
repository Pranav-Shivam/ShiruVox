from typing import Optional

from chromadb import Documents, EmbeddingFunction, Embeddings
from ollama import Client

from core.config import get_settings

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
