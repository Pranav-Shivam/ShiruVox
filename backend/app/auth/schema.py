from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class UserSchema:
    id: str
    email: str
    password_hash: str
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
