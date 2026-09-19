from typing import Generic, Optional, TypeVar

from fastapi import HTTPException, status
from pydantic import BaseModel

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    success: bool
    message: str
    data: Optional[T] = None


def ok(data: object = None, message: str = "OK") -> ApiResponse:
    return ApiResponse(success=True, message=message, data=data)


def created(data: object = None, message: str = "Created") -> ApiResponse:
    return ApiResponse(success=True, message=message, data=data)


def no_content(message: str = "Deleted") -> ApiResponse:
    return ApiResponse(success=True, message=message, data=None)


def not_found(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=message)


def bad_request(message: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)


def unauthorized(message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=message,
        headers={"WWW-Authenticate": "Bearer"},
    )
