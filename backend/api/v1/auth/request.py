from pydantic import BaseModel


class RegisterRequest(BaseModel):
    email: str
    password: str

    model_config = {"from_attributes": True}


class LoginRequest(BaseModel):
    email: str
    password: str

    model_config = {"from_attributes": True}
