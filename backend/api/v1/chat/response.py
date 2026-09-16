from typing import Optional

from pydantic import BaseModel


class ConversationResponse(BaseModel):
    id: str
    source_type: str
    source_id: str

    model_config = {"from_attributes": True}


class MessageResponse(BaseModel):
    id: str
    role: str
    persona_id: Optional[str] = None
    content: str
    citations: list
    status: str

    model_config = {"from_attributes": True}


class MessageListResponse(BaseModel):
    items: list[MessageResponse]
    total: int
    page: int
    page_size: int

    model_config = {"from_attributes": True}
