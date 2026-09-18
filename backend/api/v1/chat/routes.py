import json
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Response
from fastapi.responses import StreamingResponse

from api.v1.chat.request import DualLearnerRequest, SendMessageRequest
from api.v1.chat.response import ConversationResponse, MessageListResponse, MessageResponse
from app.chat.repository import ConversationRepository, MessageRepository
from app.chat.service import ChatService
from app.documents.repository import DocumentRepository
from app.llm.base import LLMError
from app.llm.registry import resolve_provider_name
from app.retrieval.enum import SourceType
from app.youtube.repository import VideoRepository
from core.db import get_db_client
from core.security import get_current_user_id, get_session_llm_override
from core.utils.api_status_mapping import ApiResponse, bad_request, not_found, ok

router = APIRouter(tags=["Chat"])
_service = ChatService()
_conversations = ConversationRepository()
_messages = MessageRepository()
_documents = DocumentRepository()
_videos = VideoRepository()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]
SessionLlm = Annotated[tuple[Optional[str], Optional[str]], Depends(get_session_llm_override)]


def _resolve_provider(provider: Optional[str]) -> str:
    try:
        return resolve_provider_name(provider)
    except LLMError as exc:
        raise bad_request(str(exc))


def _assert_owns_source(client, user_id: str, source_type: SourceType, source_id: str) -> None:
    # SAME pattern as api/v1/retrieval/routes.py's _assert_owns_source — this exists
    # specifically because Plan 2a's final review found this exact class of bug
    # (an authenticated route that never checks source ownership) FOUR separate times,
    # including once on a route shaped just like this one (POST with a source id in the
    # request path, not an obvious "by id" resource route). Do not remove or skip this
    # for either SSE route below, even though ChatService itself deliberately does NOT
    # do this check (it trusts its caller by design — this route IS that caller).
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
    "/{source_type}/{source_id}/messages",
    summary="Send a chat message (SSE)",
    description="Streams the assistant's reply as it generates, always using HyDE-assisted retrieval plus conversation history.",
)
def send_message(source_type: SourceType, source_id: str, payload: SendMessageRequest, client: DBClient, user_id: CurrentUserId, session_llm: SessionLlm):
    _assert_owns_source(client, user_id, source_type, source_id)
    session_provider, session_api_key = session_llm
    provider_name = _resolve_provider(session_provider or payload.provider)

    def event_stream():
        for chunk in _service.send_message(
            client, user_id, source_type.value, source_id, payload.content,
            persona_id=payload.persona_id, page_number=payload.page_number, page_window=payload.page_window,
            provider_name=provider_name, api_key=session_api_key,
        ):
            yield chunk
    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post(
    "/{source_type}/{source_id}/dual-learner",
    summary="Run a dual-learner turn (SSE)",
    description="Streams both personas' replies in sequence, each chunk tagged with which persona is speaking.",
)
def dual_learner(source_type: SourceType, source_id: str, payload: DualLearnerRequest, client: DBClient, user_id: CurrentUserId, session_llm: SessionLlm):
    _assert_owns_source(client, user_id, source_type, source_id)
    session_provider, session_api_key = session_llm
    provider_name = _resolve_provider(session_provider or payload.provider)

    def event_stream():
        for persona_id, text_chunk in _service.dual_learner_turn(
            client, user_id, source_type.value, source_id, user_message=payload.user_message,
            page_number=payload.page_number, page_window=payload.page_window,
            provider_name=provider_name, api_key=session_api_key,
        ):
            yield f"data: {json.dumps({'persona': persona_id, 'delta': text_chunk})}\n\n"
    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get(
    "/conversations",
    response_model=ApiResponse[list[ConversationResponse]],
    summary="List my conversations",
    description="Returns all conversations owned by the current user.",
)
def list_conversations(client: DBClient, user_id: CurrentUserId):
    conversations = _conversations.list_by_user(client, user_id)
    return ok([ConversationResponse(id=c.id, source_type=c.source_type, source_id=c.source_id) for c in conversations],
              message="Conversations retrieved.")


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=ApiResponse[MessageListResponse],
    summary="Get a conversation's message history",
    description="Returns paginated message history for a conversation owned by the current user.",
)
def get_messages(conversation_id: str, client: DBClient, user_id: CurrentUserId, page: int = 1, page_size: int = 50):
    conversation = _conversations.get_by_id(client, conversation_id)
    if conversation is None or conversation.user_id != user_id:
        raise not_found("Conversation not found.")
    items, total = _messages.list_by_conversation(client, conversation_id, page=page, page_size=page_size)
    response = MessageListResponse(
        items=[MessageResponse(id=m.id, role=m.role, persona_id=m.persona_id, content=m.content,
                                citations=m.citations, status=m.status) for m in items],
        total=total, page=page, page_size=page_size,
    )
    return ok(response, message="Messages retrieved.")


@router.get(
    "/conversations/{conversation_id}/export",
    summary="Export a conversation as Markdown",
    description="Returns the full conversation history as a downloadable Markdown document.",
)
def export_conversation(conversation_id: str, client: DBClient, user_id: CurrentUserId):
    conversation = _conversations.get_by_id(client, conversation_id)
    if conversation is None or conversation.user_id != user_id:
        raise not_found("Conversation not found.")

    items, _ = _messages.list_by_conversation(client, conversation_id, page=1, page_size=10_000)
    lines = [f"# Conversation — {conversation.source_type} {conversation.source_id}\n"]
    for m in items:
        speaker = f"**{m.persona_id.title()}:**" if m.persona_id else ("**User:**" if m.role == "user" else "**Assistant:**")
        lines.append(f"{speaker}\n\n{m.content}\n")
    markdown = "\n".join(lines)
    return Response(content=markdown, media_type="text/markdown")
