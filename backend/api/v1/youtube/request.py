from pydantic import BaseModel, Field


class SubmitVideoRequest(BaseModel):
    url: str = Field(min_length=1)

    model_config = {"from_attributes": True}
