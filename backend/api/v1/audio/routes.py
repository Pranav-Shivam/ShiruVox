from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, UploadFile
from fastapi.responses import StreamingResponse

from api.v1.audio.response import AudioResponse
from app.audio.constant import AUDIO_CONTENT_TYPES
from app.audio.repository import AudioRepository
from app.audio.service import AudioService, AudioStorageMissingError, UnsupportedAudioFormatError
from core.db import get_db_client
from core.security import get_current_user_id
from core.utils.api_status_mapping import ApiResponse, bad_request, created, no_content, not_found, ok

router = APIRouter(tags=["Audio"])
_service = AudioService()
_audio = AudioRepository()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]


def _to_response(audio) -> AudioResponse:
    return AudioResponse(
        id=audio.id, filename=audio.filename, duration_seconds=audio.duration_seconds, status=audio.status
    )


@router.post(
    "/",
    response_model=ApiResponse[AudioResponse],
    status_code=201,
    summary="Upload an audio file",
    description="Uploads an audio file for playback. No transcription, chunking, or indexing is performed.",
)
def upload(file: UploadFile, client: DBClient, user_id: CurrentUserId):
    audio_bytes = file.file.read()
    try:
        audio = _service.upload_audio(client, user_id, file.filename, audio_bytes)
    except UnsupportedAudioFormatError as exc:
        raise bad_request(str(exc))
    message = "Audio uploaded, but saving failed." if audio.status == "failed" else "Audio uploaded."
    return created(_to_response(audio), message=message)


@router.get(
    "",
    response_model=ApiResponse[list[AudioResponse]],
    summary="List my audio tracks",
    description="Returns all audio tracks owned by the current user.",
)
def list_audio(client: DBClient, user_id: CurrentUserId):
    tracks = _audio.list_by_user(client, user_id)
    return ok([_to_response(t) for t in tracks], message="Audio tracks retrieved.")


@router.get(
    "/{audio_id}",
    response_model=ApiResponse[AudioResponse],
    summary="Get an audio track",
    description="Returns a single audio track's metadata by id.",
)
def get_audio(audio_id: str, client: DBClient, user_id: CurrentUserId):
    audio = _audio.get_by_id(client, audio_id)
    if audio is None or audio.user_id != user_id:
        raise not_found("Audio track not found.")
    return ok(_to_response(audio), message="Audio track retrieved.")


@router.get(
    "/{audio_id}/stream",
    summary="Stream an audio track",
    description="Streams the raw audio bytes for playback, with the content type inferred from the stored format.",
)
def stream_audio(audio_id: str, client: DBClient, user_id: CurrentUserId):
    audio = _audio.get_by_id(client, audio_id)
    if audio is None or audio.user_id != user_id:
        raise not_found("Audio track not found.")
    try:
        audio = _service.get_playable(client, user_id, audio_id)
    except AudioStorageMissingError as exc:
        raise bad_request(str(exc))

    path = Path(audio.storage_path)
    content_type = AUDIO_CONTENT_TYPES.get(path.suffix.lstrip(".").lower(), "application/octet-stream")

    def iterfile():
        with open(path, "rb") as f:
            yield from f

    return StreamingResponse(iterfile(), media_type=content_type)


@router.delete(
    "/{audio_id}",
    response_model=ApiResponse,
    summary="Delete an audio track",
    description="Soft-deletes an audio track. The underlying file on disk is left in place.",
)
def delete_audio(audio_id: str, client: DBClient, user_id: CurrentUserId):
    audio = _audio.get_by_id(client, audio_id)
    if audio is None or audio.user_id != user_id:
        raise not_found("Audio track not found.")
    _service.delete_audio(client, user_id, audio_id)
    return no_content(message="Audio track deleted.")
