from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class VoiceTurnSchema:
    id: str
    user_id: str
    session_id: str
    role: str
    content: str
    salience: float = 0.0
    created_at: Optional[datetime] = None


@dataclass
class VoiceFactSchema:
    id: str
    user_id: str
    text: str
    source_turn_id: Optional[str] = None
    created_at: Optional[datetime] = None
