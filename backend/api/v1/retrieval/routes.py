from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.retrieval.request import SearchRequest
from api.v1.retrieval.response import RetrievalHitResponse, SearchResponse
from app.documents.repository import DocumentRepository
from app.llm.base import LLMError
from app.llm.registry import resolve_provider_name
from app.retrieval.enum import SourceType
from app.retrieval.service import RetrievalService
from app.youtube.repository import VideoRepository
from core.db import get_db_client
from core.security import get_current_user_id
from core.utils.api_status_mapping import ApiResponse, bad_request, not_found, ok

router = APIRouter(tags=["Retrieval"])
_service = RetrievalService()
_documents = DocumentRepository()
_videos = VideoRepository()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]


def _assert_owns_source(client, user_id: str, source_type: SourceType, source_id: str) -> None:
    if source_type == SourceType.DOCUMENT:
        doc = _documents.get_by_id(client, source_id)
        if doc is None or doc.user_id != user_id:
            raise not_found("Source not found.")
    elif source_type == SourceType.VIDEO:
        video = _videos.get_by_id(client, source_id)
        if video is None or video.user_id != user_id:
            raise not_found("Source not found.")
    else:
        raise not_found("Source not found.")


@router.post(
    "/search",
    response_model=ApiResponse[SearchResponse],
    summary="Hybrid search within a source",
    description="Runs HyDE-assisted vector search and Postgres keyword search over a source's chunks, merged via Reciprocal Rank Fusion.",
)
def search(payload: SearchRequest, client: DBClient, user_id: CurrentUserId):
    _assert_owns_source(client, user_id, payload.source_type, payload.source_id)
    try:
        provider_name = resolve_provider_name(payload.provider)
    except LLMError as exc:
        raise bad_request(str(exc))
    hits = _service.hybrid_search(
        client,
        source_type=payload.source_type.value,
        source_id=payload.source_id,
        query=payload.query,
        n_results=payload.n_results,
        page_number=payload.page_number,
        page_window=payload.page_window,
        provider_name=provider_name,
    )
    response = SearchResponse(
        hits=[RetrievalHitResponse(chunk_id=h.chunk_id, text=h.text, page_number=h.page_number,
                                    timestamp_seconds=h.timestamp_seconds) for h in hits]
    )
    return ok(response, message="Search completed.")
