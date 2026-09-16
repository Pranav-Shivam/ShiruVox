from pydantic import BaseModel, Field


class AssignTagRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)

    model_config = {"from_attributes": True}
