from chromadb import Documents, EmbeddingFunction, Embeddings
from ollama import Client

from core.config import get_settings


class OllamaEmbeddingFunction(EmbeddingFunction):
    def __init__(self, model: str = "nomic-embed-text") -> None:
        self._client = Client(host=get_settings().ollama_host)
        self._model = model

    def __call__(self, input: Documents) -> Embeddings:
        response = self._client.embed(model=self._model, input=list(input))
        return response.embeddings
