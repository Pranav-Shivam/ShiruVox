from typing import Optional

from pydantic import BaseModel, Field


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1)
    persona_id: Optional[str] = None
    page_number: Optional[int] = None
    page_window: Optional[int] = None
    provider: Optional[str] = None

    model_config = {"from_attributes": True}


class DualLearnerRequest(BaseModel):
    user_message: Optional[str] = None
    page_number: Optional[int] = None
    page_window: Optional[int] = None
    provider: Optional[str] = None

    model_config = {"from_attributes": True}
