from pydantic import BaseModel


class CleanedTextResponse(BaseModel):
    cleaned_text: str

    model_config = {"from_attributes": True}
