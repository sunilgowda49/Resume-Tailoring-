from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, Header
from jwt import PyJWKClient

from core.config import Settings, get_settings
from core.exceptions import UnauthorizedError
from core.logging import get_logger

logger = get_logger(__name__)

_jwks_clients: dict[str, PyJWKClient] = {}


@dataclass(frozen=True)
class AuthUser:
    id: str
    email: str | None
    mode: str  # "local" | "supabase"


def _get_jwks_client(supabase_url: str) -> PyJWKClient:
    clean_url = supabase_url.rstrip("/")
    if clean_url not in _jwks_clients:
        jwks_uri = f"{clean_url}/auth/v1/.well-known/jwks.json"
        _jwks_clients[clean_url] = PyJWKClient(jwks_uri)
    return _jwks_clients[clean_url]


def verify_supabase_token(token: str, settings: Settings) -> AuthUser:
    """Verify a Supabase Auth JWT using either HS256 secret or JWKS public keys."""
    if settings.supabase_jwt_secret.strip():
        try:
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret.strip(),
                algorithms=["HS256"],
                audience="authenticated",
                leeway=15,
            )
            sub = str(payload.get("sub") or "")
            if not sub:
                raise UnauthorizedError("Invalid token: missing subject claim.")
            return AuthUser(
                id=sub,
                email=payload.get("email"),
                mode="supabase",
            )
        except jwt.PyJWTError as exc:
            raise UnauthorizedError(f"Invalid or expired authentication token: {exc}") from exc

    if settings.supabase_url.strip():
        try:
            jwks_client = _get_jwks_client(settings.supabase_url)
            signing_key = jwks_client.get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256", "ES256"],
                audience="authenticated",
                leeway=15,
            )
            sub = str(payload.get("sub") or "")
            if not sub:
                raise UnauthorizedError("Invalid token: missing subject claim.")
            return AuthUser(
                id=sub,
                email=payload.get("email"),
                mode="supabase",
            )
        except jwt.PyJWTError as exc:
            raise UnauthorizedError(f"Invalid or expired authentication token: {exc}") from exc

    raise UnauthorizedError("Supabase auth is enabled but no verification key is configured.")


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
    settings: Settings = Depends(get_settings),
) -> AuthUser:
    """
    Resolve the authenticated user.
    When Supabase env vars are omitted, operates seamlessly in local single-user mode.
    """
    if not settings.supabase_auth_enabled:
        return AuthUser(id="local-user", email=None, mode="local")

    if not authorization or not authorization.lower().startswith("bearer "):
        raise UnauthorizedError("Authentication required. Please sign in to continue.")

    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise UnauthorizedError("Bearer token is empty.")

    return verify_supabase_token(token, settings)
