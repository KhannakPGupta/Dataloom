"""Built-in password hashing (bcrypt) and JWT authentication for Dataloom."""

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings
from app.db.repository import SQLRepository, get_repository
from app.models.db import AuthenticatedUser

_bearer_scheme = HTTPBearer(auto_error=False)

DEV_LOCAL_USER_ID = "00000000-0000-0000-0000-000000000001"
DEV_LOCAL_USER_EMAIL = "dev@dataloom.local"
DEV_LOCAL_USER_NAME = "Local Dev"


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password securely with bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except ValueError:
        return False


def create_access_token(
    *,
    user_id: str,
    email: str,
    display_name: str,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> str:
    """Issue a signed JWT access token for an authenticated user."""
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.jwt_expire_minutes))
    payload = {
        "sub": user_id,
        "email": email,
        "display_name": display_name,
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str, settings: Settings) -> AuthenticatedUser:
    """Validate a Bearer JWT token and return the authenticated user identity."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise _unauthorized("Authentication token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise _unauthorized("Invalid authentication token.") from exc

    user_id = str(payload.get("sub", "")).strip()
    email = str(payload.get("email", "")).strip()
    display_name = str(payload.get("display_name") or email.split("@")[0] or "User")
    if not user_id or not email:
        raise _unauthorized("Authentication token is missing required user claims.")

    return AuthenticatedUser(
        id=user_id,
        email=email,
        display_name=display_name,
        is_dev_user=False,
    )


def get_app_settings(request: Request) -> Settings:
    """Retrieve Settings attached to the active FastAPI app instance."""
    return request.app.state.settings


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    repo: SQLRepository = Depends(get_repository),
) -> AuthenticatedUser:
    """FastAPI dependency authenticating every protected endpoint."""
    settings = get_app_settings(request)

    if credentials is None or not credentials.credentials.strip():
        if settings.is_dev_auth_bypass_active:
            profile = repo.get_or_create_dev_user(
                user_id=DEV_LOCAL_USER_ID,
                email=DEV_LOCAL_USER_EMAIL,
                display_name=DEV_LOCAL_USER_NAME,
            )
            return AuthenticatedUser(
                id=profile.id,
                email=profile.email,
                display_name=profile.display_name,
                is_dev_user=True,
            )
        raise _unauthorized("Missing Bearer authentication token.")

    user = decode_access_token(credentials.credentials.strip(), settings)
    if repo.get_user_by_id(user.id) is None:
        raise _unauthorized("Account no longer exists or session is invalid.")
    return user
