from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class DocumentSchema:
    id: str
    user_id: str
    title: str
    filename: str
    page_count: Optional[int] = None
    status: str = "pending"
    storage_path: Optional[str] = None
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None


@dataclass
class TagSchema:
    id: str
    user_id: str
    name: str
