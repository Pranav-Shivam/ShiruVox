from typing import Optional

import chromadb

from app.vectorstore.embedding import OllamaEmbeddingFunction
from core.config import get_settings

_client: Optional[chromadb.ClientAPI] = None


def get_chroma_client() -> chromadb.ClientAPI:
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(path=get_settings().chroma_persist_dir)
    return _client


def close_chroma_client() -> None:
    global _client
    _client = None


class VectorStore:
    def __init__(self, source_id: str) -> None:
        client = get_chroma_client()
        self._collection = client.get_or_create_collection(
            name=f"source_{source_id}",
            embedding_function=OllamaEmbeddingFunction(model=get_settings().embedding_model),
        )

    def add(self, ids: list[str], documents: list[str], metadatas: Optional[list[dict]] = None) -> None:
        self._collection.add(ids=ids, documents=documents, metadatas=metadatas)

    def query(self, query_text: str, n_results: int = 5) -> list[dict]:
        result = self._collection.query(query_texts=[query_text], n_results=n_results)
        hits = []
        for i in range(len(result["ids"][0])):
            hits.append({
                "id": result["ids"][0][i],
                "document": result["documents"][0][i],
                "metadata": result["metadatas"][0][i] if result.get("metadatas") else None,
                "distance": result["distances"][0][i] if result.get("distances") else None,
            })
        return hits

    def delete(self, ids: list[str]) -> None:
        self._collection.delete(ids=ids)
