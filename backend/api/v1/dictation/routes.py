from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.dictation.request import CleanTextRequest
from api.v1.dictation.response import CleanedTextResponse
from app.dictation.service import DictationService
from app.llm.base import LLMError
from app.llm.registry import resolve_provider_name
from core.security import get_current_user_id
from core.utils.api_status_mapping import ApiResponse, bad_request, ok

router = APIRouter(tags=["Dictation"])
_service = DictationService()
CurrentUserId = Annotated[str, Depends(get_current_user_id)]


@router.post(
    "/",
    response_model=ApiResponse[CleanedTextResponse],
    summary="Clean up a raw dictation transcript",
    description=(
        "Runs a raw speech-to-text transcript (captured client-side via the browser's "
        "Web Speech API - no audio is ever sent to the backend) through an LLM to fix "
        "grammar, punctuation, and filler words. Stateless: nothing is persisted."
    ),
)
def clean_text(payload: CleanTextRequest, user_id: CurrentUserId):
    try:
        provider_name = resolve_provider_name(payload.provider)
        cleaned = _service.clean_text(payload.text, provider_name=provider_name, model=payload.model)
    except LLMError as exc:
        raise bad_request(str(exc))
    return ok(CleanedTextResponse(cleaned_text=cleaned), message="Transcript cleaned.")
