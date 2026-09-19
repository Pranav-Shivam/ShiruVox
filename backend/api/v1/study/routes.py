from typing import Annotated, Optional

from fastapi import APIRouter, Depends

from api.v1.study.response import PageSummaryResponse
from app.documents.repository import DocumentRepository
from app.study.service import StudyService
from core.db import get_db_client
from core.security import get_current_user_id, get_session_llm_override
from core.utils.api_status_mapping import ApiResponse, not_found, ok

router = APIRouter(tags=["Study"])
_service = StudyService()
_documents = DocumentRepository()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]
SessionLlm = Annotated[tuple[Optional[str], Optional[str]], Depends(get_session_llm_override)]


@router.get(
    "/{document_id}/pages/{page_number}",
    response_model=ApiResponse[PageSummaryResponse],
    summary="Get a page's AI explanation and key terms",
    description="Returns the cached explanation/key-terms for a document page, generating and caching it on first request.",
)
def get_page_summary(document_id: str, page_number: int, client: DBClient, user_id: CurrentUserId, session_llm: SessionLlm):
    doc = _documents.get_by_id(client, document_id)
    if doc is None or doc.user_id != user_id:
        raise not_found("Page not found for this document.")
    session_provider, session_api_key = session_llm
    summary = _service.get_or_generate(client, document_id, page_number, provider_name=session_provider, api_key=session_api_key)
    if summary is None:
        raise not_found("Page not found for this document.")
    return ok(
        PageSummaryResponse(document_id=summary.document_id, page_number=summary.page_number,
                             extracted_info=summary.extracted_info, explained_simple=summary.explained_simple,
                             key_terms=summary.key_terms),
        message="Page summary retrieved.",
    )
