"""Authentication dependency enforcing Supabase JWT verification."""

from typing import Callable

import httpx
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings
from app.models.db import AuthenticatedUser

_bearer_scheme = HTTPBearer(auto_error=False)

DEV_LOCAL_USER_ID = "00000000-0000-0000-0000-000000000001"
DEV_LOCAL_USER_EMAIL = "dev@dataloom.local"


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def verify_hs256_jwt(token: str, secret: str) -> AuthenticatedUser:
    """Verify a Supabase HS256 JWT locally using the project's JWT secret."""
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            audience="authenticated",
            options={"require": ["sub", "exp"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise _unauthorized("Authentication token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise _unauthorized("Invalid authentication token.") from exc

    user_id = str(payload.get("sub", "")).strip()
    if not user_id:
        raise _unauthorized("Authentication token is missing user subject.")

    return AuthenticatedUser(
        id=user_id,
        email=payload.get("email"),
        role=str(payload.get("role") or "authenticated"),
        access_token=token,
        is_dev_user=False,
    )


def verify_token_with_supabase(
    token: str,
    settings: Settings,
    http_client: httpx.Client | None = None,
) -> AuthenticatedUser:
    """Verify any Supabase access token (HS256/ES256/RS256) via Supabase Auth API."""
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/user"
    headers = {
        "Authorization": f"Bearer {token}",
        "apikey": settings.supabase_anon_key,
    }

    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=10.0)
    try:
        response = client.get(url, headers=headers)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to reach Supabase authentication service.",
        ) from exc
    finally:
        if owns_client:
            client.close()

    if response.status_code != status.HTTP_200_OK:
        raise _unauthorized("Invalid or expired Supabase session token.")

    data = response.json()
    user_id = str(data.get("id", "")).strip()
    if not user_id:
        raise _unauthorized("Supabase user payload missing id.")

    return AuthenticatedUser(
        id=user_id,
        email=data.get("email"),
        role=str(data.get("role") or "authenticated"),
        access_token=token,
        is_dev_user=False,
    )


def get_app_settings(request: Request) -> Settings:
    """Retrieve Settings attached to the active FastAPI app instance."""
    return request.app.state.settings


def get_http_client_factory(request: Request) -> Callable[[], httpx.Client] | None:
    """Optional injectable httpx.Client factory for deterministic unit tests."""
    return getattr(request.app.state, "http_client_factory", None)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> AuthenticatedUser:
    """FastAPI dependency that authenticates every protected request."""
    settings = get_app_settings(request)

    if credentials is None or not credentials.credentials.strip():
        if settings.is_dev_auth_bypass_active:
            return AuthenticatedUser(
                id=DEV_LOCAL_USER_ID,
                email=DEV_LOCAL_USER_EMAIL,
                role="authenticated",
                access_token="",
                is_dev_user=True,
            )
        raise _unauthorized("Missing Bearer authentication token.")

    token = credentials.credentials.strip()

    if settings.supabase_jwt_secret.strip():
        return verify_hs256_jwt(token, settings.supabase_jwt_secret.strip())

    if settings.is_supabase_configured:
        factory = get_http_client_factory(request)
        if factory is not None:
            with factory() as client:
                return verify_token_with_supabase(token, settings, http_client=client)
        return verify_token_with_supabase(token, settings)

    if settings.is_dev_auth_bypass_active:
        return AuthenticatedUser(
            id=DEV_LOCAL_USER_ID,
            email=DEV_LOCAL_USER_EMAIL,
            role="authenticated",
            access_token=token,
            is_dev_user=True,
        )

    raise _unauthorized(
        "Authentication is not configured. Set SUPABASE_URL & SUPABASE_ANON_KEY "
        "in .env (or DEV_AUTH_BYPASS=true for local development)."
    )
