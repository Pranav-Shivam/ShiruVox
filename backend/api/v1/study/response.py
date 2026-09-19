from pydantic import BaseModel


class PageSummaryResponse(BaseModel):
    document_id: str
    page_number: int
    extracted_info: str
    explained_simple: str
    key_terms: str

    model_config = {"from_attributes": True}
