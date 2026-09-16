from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.retrieval.request import SearchRequest
from api.v1.retrieval.response import RetrievalHitResponse, SearchResponse
from app.retrieval.service import RetrievalService
from core.db import get_db_client
from core.utils.api_status_mapping import ApiResponse, ok

router = APIRouter(tags=["Retrieval"])
_service = RetrievalService()
DBClient = Annotated[object, Depends(get_db_client)]


@router.post(
    "/search",
    response_model=ApiResponse[SearchResponse],
    summary="Hybrid search within a source",
    description="Runs HyDE-assisted vector search and Postgres keyword search over a source's chunks, merged via Reciprocal Rank Fusion.",
)
def search(payload: SearchRequest, client: DBClient):
    hits = _service.hybrid_search(
        client,
        source_type=payload.source_type,
        source_id=payload.source_id,
        query=payload.query,
        n_results=payload.n_results,
        page_number=payload.page_number,
        page_window=payload.page_window,
    )
    response = SearchResponse(
        hits=[RetrievalHitResponse(chunk_id=h.chunk_id, text=h.text, page_number=h.page_number,
                                    timestamp_seconds=h.timestamp_seconds) for h in hits]
    )
    return ok(response, message="Search completed.")
