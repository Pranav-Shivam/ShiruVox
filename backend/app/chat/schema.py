from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class ConversationSchema:
    id: str
    user_id: str
    source_type: str
    source_id: str
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None


@dataclass
class MessageSchema:
    id: str
    conversation_id: str
    role: str
    content: str
    persona_id: Optional[str] = None
    citations: list = None
    status: str = "ok"
    created_at: Optional[datetime] = None

    def __post_init__(self):
        if self.citations is None:
            self.citations = []
