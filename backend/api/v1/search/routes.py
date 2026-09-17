from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.search.request import GlobalSearchRequest
from api.v1.search.response import GlobalSearchHitResponse, GlobalSearchResponse
from app.llm.base import LLMError
from app.llm.registry import resolve_provider_name
from app.search.service import SearchService
from core.db import get_db_client
from core.security import get_current_user_id
from core.utils.api_status_mapping import ApiResponse, bad_request, ok

router = APIRouter(tags=["Search"])
_service = SearchService()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]


@router.post(
    "",
    response_model=ApiResponse[GlobalSearchResponse],
    summary="Search across all my documents and videos",
    description="Runs hybrid search across every source the current user owns.",
)
def global_search(payload: GlobalSearchRequest, client: DBClient, user_id: CurrentUserId):
    try:
        provider_name = resolve_provider_name(payload.provider)
    except LLMError as exc:
        raise bad_request(str(exc))
    hits = _service.global_search(client, user_id, payload.query, n_results=payload.n_results, provider_name=provider_name)
    response = GlobalSearchResponse(
        hits=[GlobalSearchHitResponse(chunk_id=h.chunk_id, text=h.text, page_number=h.page_number,
                                       timestamp_seconds=h.timestamp_seconds) for h in hits]
    )
    return ok(response, message="Search completed.")
