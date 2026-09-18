from typing import Annotated, Optional

from fastapi import APIRouter, Depends

from api.v1.youtube.request import SubmitVideoRequest
from api.v1.youtube.response import (
    TranscriptChunkResponse,
    VideoBlockResponse,
    VideoBlocksResponse,
    VideoResponse,
    VideoTranscriptResponse,
)
from app.retrieval.repository import ChunkRepository
from app.youtube.repository import VideoRepository
from app.youtube.service import YouTubeService
from core.db import get_db_client
from core.security import get_current_user_id, get_session_llm_override
from core.utils.api_status_mapping import ApiResponse, created, no_content, not_found, ok

router = APIRouter(tags=["YouTube"])
_service = YouTubeService()
_videos = VideoRepository()
_chunks = ChunkRepository()
DBClient = Annotated[object, Depends(get_db_client)]
CurrentUserId = Annotated[str, Depends(get_current_user_id)]
SessionLlm = Annotated[tuple[Optional[str], Optional[str]], Depends(get_session_llm_override)]


def _to_response(video) -> VideoResponse:
    return VideoResponse(id=video.id, url=video.url, video_id=video.video_id, title=video.title, status=video.status)


@router.post(
    "",
    response_model=ApiResponse[VideoResponse],
    status_code=201,
    summary="Submit a YouTube URL",
    description="Fetches the video's transcript, chunks it into time windows, and embeds it for retrieval.",
)
def submit(payload: SubmitVideoRequest, client: DBClient, user_id: CurrentUserId):
    video = _service.ingest_url(client, user_id, payload.url)
    message = "Video submitted, but processing failed." if video.status == "failed" else "Video submitted."
    return created(_to_response(video), message=message)


@router.get(
    "",
    response_model=ApiResponse[list[VideoResponse]],
    summary="List my videos",
    description="Returns all videos submitted by the current user.",
)
def list_videos(client: DBClient, user_id: CurrentUserId):
    videos = _videos.list_by_user(client, user_id)
    return ok([_to_response(v) for v in videos], message="Videos retrieved.")


@router.get(
    "/{video_row_id}",
    response_model=ApiResponse[VideoResponse],
    summary="Get a video",
    description="Returns a single submitted video by id.",
)
def get_video(video_row_id: str, client: DBClient, user_id: CurrentUserId):
    video = _videos.get_by_id(client, video_row_id)
    if video is None or video.user_id != user_id:
        raise not_found("Video not found.")
    return ok(_to_response(video), message="Video retrieved.")


@router.get(
    "/{video_row_id}/transcript",
    response_model=ApiResponse[VideoTranscriptResponse],
    summary="Get a video's full transcript",
    description="Returns the video's ingested transcript chunks in order.",
)
def get_video_transcript(video_row_id: str, client: DBClient, user_id: CurrentUserId):
    video = _videos.get_by_id(client, video_row_id)
    if video is None or video.user_id != user_id:
        raise not_found("Video not found.")
    chunks = _chunks.list_by_source(client, "video", video_row_id)
    response = VideoTranscriptResponse(
        video_id=video_row_id,
        chunks=[
            TranscriptChunkResponse(position=c.position, timestamp_seconds=c.timestamp_seconds, text=c.text)
            for c in chunks
        ],
    )
    return ok(response, message="Transcript retrieved.")


@router.get(
    "/{video_row_id}/blocks",
    response_model=ApiResponse[VideoBlocksResponse],
    summary="Get a video's AI explanation, block by block",
    description=(
        "Returns the video's cached explanation blocks (each a semantically-coherent segment "
        "of the transcript with its own full explanation and key terms), generating and "
        "caching them on first request."
    ),
)
def get_video_blocks(video_row_id: str, client: DBClient, user_id: CurrentUserId, session_llm: SessionLlm):
    video = _videos.get_by_id(client, video_row_id)
    if video is None or video.user_id != user_id:
        raise not_found("Video not found.")
    session_provider, session_api_key = session_llm
    blocks = _service.generate_video_blocks(client, user_id, video_row_id, provider_name=session_provider, api_key=session_api_key)
    return ok(
        VideoBlocksResponse(
            video_id=video_row_id,
            blocks=[
                VideoBlockResponse(
                    block_number=b.block_number, start_seconds=b.start_seconds, end_seconds=b.end_seconds,
                    explanation=b.explanation, key_terms=b.key_terms,
                )
                for b in blocks
            ],
        ),
        message="Video explanation blocks retrieved.",
    )


@router.post(
    "/{video_row_id}/refresh",
    response_model=ApiResponse[VideoResponse],
    summary="Refresh a video",
    description=(
        "Re-fetches the video's transcript from its stored URL, replacing this video's "
        "chunks and embeddings, without deleting the video itself."
    ),
)
def refresh_video(video_row_id: str, client: DBClient, user_id: CurrentUserId):
    video = _videos.get_by_id(client, video_row_id)
    if video is None or video.user_id != user_id:
        raise not_found("Video not found.")
    video = _service.refresh_video(client, user_id, video_row_id)
    message = "Video refreshed, but processing failed." if video.status == "failed" else "Video refreshed."
    return ok(_to_response(video), message=message)


@router.delete(
    "/{video_row_id}",
    response_model=ApiResponse,
    summary="Delete a video",
    description="Deletes a video's chunks, notes, and conversations, then soft-deletes it.",
)
def delete_video(video_row_id: str, client: DBClient, user_id: CurrentUserId):
    video = _videos.get_by_id(client, video_row_id)
    if video is None or video.user_id != user_id:
        raise not_found("Video not found.")
    _service.delete_video(client, user_id, video_row_id)
    return no_content(message="Video deleted.")
