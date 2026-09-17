from typing import Annotated

from fastapi import APIRouter, Depends

from api.v1.notes.request import UpdateNoteRequest
from api.v1.notes.response import NoteResponse
from app.notes.repository import NoteRepository
from core.db import get_db_client
from core.security import get_current_user_id
from core.utils.api_status_mapping import ApiResponse, ok

router = APIRouter(tags=["Notes"])
_notes = NoteRepository()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]


@router.get(
    "/{source_type}/{source_id}",
    response_model=ApiResponse[NoteResponse],
    summary="Get (or create) my note for a source",
    description="Returns the current user's note content for a source, creating an empty note on first access.",
)
def get_note(source_type: str, source_id: str, client: DBClient, user_id: CurrentUserId):
    note = _notes.get_or_create(client, user_id, source_type, source_id)
    return ok(NoteResponse(source_type=note.source_type, source_id=note.source_id, content=note.content),
              message="Note retrieved.")


@router.put(
    "/{source_type}/{source_id}",
    response_model=ApiResponse[NoteResponse],
    summary="Update my note for a source",
    description="Overwrites the current user's note content for a source (autosave endpoint).",
)
def update_note(source_type: str, source_id: str, payload: UpdateNoteRequest, client: DBClient, user_id: CurrentUserId):
    note = _notes.get_or_create(client, user_id, source_type, source_id)
    updated = _notes.update_content(client, note.id, payload.content)
    return ok(NoteResponse(source_type=updated.source_type, source_id=updated.source_id, content=updated.content),
              message="Note updated.")
