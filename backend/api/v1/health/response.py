from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str

    model_config = {"from_attributes": True}
