from dataclasses import dataclass
from typing import Optional

from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.retrieval.repository import ChunkRepository
from app.vectorstore.store import VectorStore
from core.config import get_settings

RRF_K = 60


SEARCH_MODES = ("hybrid", "vector", "keyword")


def _rrf_merge(*ranked_id_lists: list[str], k: int = RRF_K) -> list[str]:
    scores: dict[str, float] = {}
    for ranked_ids in ranked_id_lists:
        for rank, chunk_id in enumerate(ranked_ids, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores, key=lambda cid: scores[cid], reverse=True)


@dataclass
class RetrievalHit:
    chunk_id: str
    text: str
    page_number: Optional[int]
    timestamp_seconds: Optional[float]


class RetrievalService:
    def __init__(self) -> None:
        self._repo = ChunkRepository()

    def hybrid_search(
        self,
        client,
        source_type: str,
        source_id: str,
        query: str,
        n_results: int = 5,
        page_number: Optional[int] = None,
        page_window: Optional[int] = None,
        provider_name: Optional[str] = None,
        api_key: Optional[str] = None,
        use_hyde: bool = True,
        rrf_k: int = RRF_K,
        overfetch: Optional[int] = None,
        mode: str = "hybrid",
    ) -> list["RetrievalHit"]:
        if mode not in SEARCH_MODES:
            raise ValueError(f"mode must be one of {SEARCH_MODES}, got {mode!r}")

        vector_ids: list[str] = []
        if mode != "keyword":
            vector_query = query
            if use_hyde:
                provider_name = provider_name or get_settings().llm_default_provider
                hyde_provider = get_provider(provider_name, api_key=api_key)
                vector_query = hyde_provider.complete(
                    [ChatMessage(role="user", content=f"Write a short hypothetical answer to this question: {query}")]
                ).text

            vector_store = VectorStore(source_id=f"{source_type}_{source_id}")
            fetch_n = overfetch if overfetch is not None else max(n_results * 4, 10)
            vector_hits = vector_store.query(query_text=vector_query, n_results=fetch_n)
            if page_number is not None:
                lo = page_number - (page_window or 0)
                hi = page_number + (page_window or 0)
                vector_hits = [
                    h for h in vector_hits
                    if h.get("metadata") and h["metadata"].get("page_number") is not None
                    and lo <= h["metadata"]["page_number"] <= hi
                ]
            vector_ids = [h["id"] for h in vector_hits][: n_results * 2]

        keyword_ids: list[str] = []
        if mode != "vector":
            keyword_ids = self._repo.keyword_search(
                client, source_type, source_id, query, limit=n_results * 2,
                page_number=page_number, page_window=page_window,
            )

        merged_ids = _rrf_merge(vector_ids, keyword_ids, k=rrf_k)[:n_results]
        chunks = self._repo.get_by_ids(client, merged_ids)
        chunks_by_id = {c.id: c for c in chunks}
        return [
            RetrievalHit(
                chunk_id=cid,
                text=chunks_by_id[cid].text,
                page_number=chunks_by_id[cid].page_number,
                timestamp_seconds=chunks_by_id[cid].timestamp_seconds,
            )
            for cid in merged_ids if cid in chunks_by_id
        ]
