from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class VideoSchema:
    id: str
    user_id: str
    url: str
    video_id: str
    title: Optional[str] = None
    status: str = "pending"
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None


@dataclass
class VideoBlockSchema:
    id: str
    video_id: str
    block_number: int
    explanation: str
    key_terms: str
    start_seconds: Optional[float] = None
    end_seconds: Optional[float] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
