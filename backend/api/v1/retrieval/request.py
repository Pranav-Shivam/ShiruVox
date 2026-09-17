from typing import Optional

from pydantic import BaseModel, Field

from app.retrieval.enum import SourceType


class SearchRequest(BaseModel):
    source_type: SourceType
    source_id: str
    query: str = Field(min_length=1)
    n_results: int = Field(default=5, ge=1, le=50)
    page_number: Optional[int] = None
    page_window: Optional[int] = None
    provider: Optional[str] = None

    model_config = {"from_attributes": True}
