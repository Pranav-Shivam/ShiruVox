from typing import Annotated, Optional

from fastapi import Header, WebSocket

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


def get_current_user_id_ws(websocket: WebSocket) -> Optional[str]:
    """WebSocket-compatible auth: browsers cannot set custom headers on a
    native WebSocket connection, so the JWT travels as a `?token=` query
    param instead of an Authorization header. Returns None (never raises)
    so the caller can close the connection with an explicit policy-violation
    code rather than a generic 500."""
    token = websocket.query_params.get("token")
    if not token:
        return None
    payload = decode_access_token(token)
    if payload is None:
        return None
    return payload["sub"]
