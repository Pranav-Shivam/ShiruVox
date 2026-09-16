from typing import Annotated

from fastapi import Header

from core.security.jwt import decode_access_token
from core.utils.api_status_mapping import bad_request


def get_current_user_id(authorization: Annotated[str, Header()]) -> str:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise bad_request("Missing or malformed Authorization header.")
    payload = decode_access_token(token)
    if payload is None:
        raise bad_request("Invalid or expired token.")
    return payload["sub"]
