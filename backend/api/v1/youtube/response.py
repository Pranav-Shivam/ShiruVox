from typing import Optional

from pydantic import BaseModel


class VideoResponse(BaseModel):
    id: str
    url: str
    video_id: str
    title: Optional[str] = None
    status: str

    model_config = {"from_attributes": True}
