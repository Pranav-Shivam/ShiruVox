from pydantic import BaseModel


class NoteResponse(BaseModel):
    source_type: str
    source_id: str
    content: str

    model_config = {"from_attributes": True}
