from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class NoteSchema:
    id: str
    user_id: str
    source_type: str
    source_id: str
    content: str
    updated_at: Optional[datetime] = None
