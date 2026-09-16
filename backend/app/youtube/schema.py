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
