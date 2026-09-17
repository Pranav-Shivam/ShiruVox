from pydantic import BaseModel


class UpdateNoteRequest(BaseModel):
    content: str

    model_config = {"from_attributes": True}
