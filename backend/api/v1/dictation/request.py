from typing import Optional

from pydantic import BaseModel, Field


class CleanTextRequest(BaseModel):
    text: str = Field(min_length=1)
    provider: Optional[str] = None
    model: Optional[str] = None

    model_config = {"from_attributes": True}
