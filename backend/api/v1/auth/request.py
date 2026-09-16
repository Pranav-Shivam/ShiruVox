from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, field_validator


def _validate_password_byte_length(v: str) -> str:
    if len(v.encode("utf-8")) > 72:
        raise ValueError("password must be at most 72 bytes")
    return v


class RegisterRequest(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(min_length=8)]

    model_config = {"from_attributes": True}

    _validate_password = field_validator("password")(_validate_password_byte_length)


class LoginRequest(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(min_length=8)]

    model_config = {"from_attributes": True}

    _validate_password = field_validator("password")(_validate_password_byte_length)
