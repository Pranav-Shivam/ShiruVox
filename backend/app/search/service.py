from typing import Optional

from app.documents.repository import DocumentRepository
from app.retrieval.service import RetrievalHit, RetrievalService
from app.youtube.repository import VideoRepository


class SearchService:
    def __init__(self) -> None:
        self._retrieval = RetrievalService()
        self._documents = DocumentRepository()
        self._videos = VideoRepository()

    def global_search(
        self, client, user_id: str, query: str, n_results: int = 10, provider_name: Optional[str] = None,
    ) -> list[RetrievalHit]:
        sources = [("document", d.id) for d in self._documents.list_by_user(client, user_id)]
        sources += [("video", v.id) for v in self._videos.list_by_user(client, user_id)]

        all_hits: list[RetrievalHit] = []
        for source_type, source_id in sources:
            all_hits.extend(self._retrieval.hybrid_search(
                client, source_type, source_id, query, n_results=n_results, provider_name=provider_name,
            ))

        return all_hits[:n_results]
