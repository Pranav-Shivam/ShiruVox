from typing import Optional

from pydantic import BaseModel


class DocumentResponse(BaseModel):
    id: str
    title: str
    filename: str
    page_count: Optional[int] = None
    status: str

    model_config = {"from_attributes": True}


class DocumentTagsResponse(BaseModel):
    document_id: str
    tags: list[str]

    model_config = {"from_attributes": True}
