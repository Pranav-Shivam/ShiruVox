from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class AudioSchema:
    id: str
    user_id: str
    filename: str
    storage_path: Optional[str] = None
    duration_seconds: Optional[float] = None
    status: str = "pending"
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
