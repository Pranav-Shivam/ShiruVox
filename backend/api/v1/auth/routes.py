from typing import Annotated

from fastapi import APIRouter, Depends, Header, status

from api.v1.auth.request import LoginRequest, RegisterRequest
from api.v1.auth.response import TokenResponse, UserResponse
from app.auth.service import UserService
from core.db import get_db_client
from core.security import decode_access_token
from core.utils.api_status_mapping import ApiResponse, bad_request, created, not_found, ok

router = APIRouter(tags=["Auth"])
_service = UserService()
DBClient = Annotated[object, Depends(get_db_client)]


def get_current_user_id(authorization: Annotated[str, Header()]) -> str:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise bad_request("Missing or malformed Authorization header.")
    payload = decode_access_token(token)
    if payload is None:
        raise bad_request("Invalid or expired token.")
    return payload["sub"]


@router.post(
    "/register",
    response_model=ApiResponse[UserResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
    description="Creates a new user account with an email and password.",
)
def register(payload: RegisterRequest, client: DBClient):
    try:
        user = _service.register(client, payload.email, payload.password)
    except ValueError as exc:
        raise bad_request(str(exc))
    return created(UserResponse(id=user.id, email=user.email), message="User registered successfully.")


@router.post(
    "/login",
    response_model=ApiResponse[TokenResponse],
    summary="Log in",
    description="Verifies email and password, returns a JWT access token.",
)
def login(payload: LoginRequest, client: DBClient):
    token = _service.login(client, payload.email, payload.password)
    if token is None:
        raise bad_request("Invalid email or password.")
    return ok(TokenResponse(access_token=token), message="Login successful.")


@router.get(
    "/me",
    response_model=ApiResponse[UserResponse],
    summary="Get current user",
    description="Returns the authenticated user's profile, resolved from the bearer token.",
)
def me(client: DBClient, user_id: Annotated[str, Depends(get_current_user_id)]):
    user = _service.get_current_user(client, user_id)
    if user is None:
        raise not_found("User not found.")
    return ok(UserResponse(id=user.id, email=user.email), message="User retrieved successfully.")
