from typing import Annotated, Optional

from fastapi import Header, WebSocket

from app.llm.registry import VALID_PROVIDERS
from core.security.jwt import decode_access_token
from core.utils.api_status_mapping import bad_request, unauthorized


def get_current_user_id(authorization: Annotated[str, Header()]) -> str:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise unauthorized("Missing or malformed Authorization header.")
    payload = decode_access_token(token)
    if payload is None:
        raise unauthorized("Invalid or expired token.")
    return payload["sub"]


def get_session_llm_override(
    x_llm_provider: Annotated[Optional[str], Header()] = None,
    x_llm_api_key: Annotated[Optional[str], Header()] = None,
) -> tuple[Optional[str], Optional[str]]:
    """Reads the session's optional provider/key override, sent by the frontend
    as headers on every request (see LlmSessionContext, Task 6). Never persisted;
    read fresh from the request each time. Returns (None, None) when the user
    hasn't chosen a session provider, which every call site treats as
    'fall through to today's behavior.'

    This is the single point where the header pair is normalized and validated,
    so every call site (chat, study, youtube, documents) inherits the same
    guarantees without re-implementing them:
    - An empty-string header (`X-LLM-Provider: ""`) is treated as "not set",
      not as a falsy-but-present value that could bypass the registry cache
      or silently fall back to the server's env key.
    - An unknown provider name is rejected with a 400 here, rather than being
      allowed to reach `get_provider`/`resolve_provider_name` and raise an
      uncaught `ValueError` deeper in the stack.
    - A key can never travel without its paired provider: if no (valid)
      provider was supplied, the key is dropped too, so a session API key is
      never sent to a provider the user didn't explicitly choose (e.g. the
      server's default provider on a route that falls back when no provider
      header is present).
    """
    provider = x_llm_provider or None
    if provider is not None and provider not in VALID_PROVIDERS:
        raise bad_request(f"Unknown LLM provider: {provider}")
    api_key = (x_llm_api_key or None) if provider is not None else None
    return provider, api_key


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
