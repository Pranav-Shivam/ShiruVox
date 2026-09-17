from typing import Optional

from pydantic import BaseModel


class GlobalSearchHitResponse(BaseModel):
    chunk_id: str
    text: str
    page_number: Optional[int] = None
    timestamp_seconds: Optional[float] = None

    model_config = {"from_attributes": True}


class GlobalSearchResponse(BaseModel):
    hits: list[GlobalSearchHitResponse]

    model_config = {"from_attributes": True}
