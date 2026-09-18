from typing import Optional

from pydantic import BaseModel


class AudioResponse(BaseModel):
    id: str
    filename: str
    duration_seconds: Optional[float] = None
    status: str

    model_config = {"from_attributes": True}
