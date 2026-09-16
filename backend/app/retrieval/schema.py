from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class ChunkSchema:
    id: str
    source_type: str
    source_id: str
    position: int
    text: str
    page_number: Optional[int] = None
    timestamp_seconds: Optional[float] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
