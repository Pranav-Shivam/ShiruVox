from typing import Optional

from pydantic import BaseModel, Field


class GlobalSearchRequest(BaseModel):
    query: str = Field(min_length=1)
    n_results: int = Field(default=10, ge=1, le=50)
    provider: Optional[str] = None

    model_config = {"from_attributes": True}
