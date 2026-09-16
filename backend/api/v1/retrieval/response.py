from typing import Optional

from pydantic import BaseModel


class RetrievalHitResponse(BaseModel):
    chunk_id: str
    text: str
    page_number: Optional[int] = None
    timestamp_seconds: Optional[float] = None

    model_config = {"from_attributes": True}


class SearchResponse(BaseModel):
    hits: list[RetrievalHitResponse]

    model_config = {"from_attributes": True}
