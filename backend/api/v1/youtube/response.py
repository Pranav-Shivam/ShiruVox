from typing import Optional

from pydantic import BaseModel


class VideoResponse(BaseModel):
    id: str
    url: str
    video_id: str
    title: Optional[str] = None
    status: str

    model_config = {"from_attributes": True}


class TranscriptChunkResponse(BaseModel):
    position: int
    timestamp_seconds: Optional[float] = None
    text: str

    model_config = {"from_attributes": True}


class VideoTranscriptResponse(BaseModel):
    video_id: str
    chunks: list[TranscriptChunkResponse]

    model_config = {"from_attributes": True}


class VideoBlockResponse(BaseModel):
    block_number: int
    start_seconds: Optional[float] = None
    end_seconds: Optional[float] = None
    explanation: str
    key_terms: str

    model_config = {"from_attributes": True}


class VideoBlocksResponse(BaseModel):
    video_id: str
    blocks: list[VideoBlockResponse]

    model_config = {"from_attributes": True}
