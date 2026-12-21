"""Built-in authentication (signup, login) and user profile/account management routes."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import (
    create_access_token,
    get_app_settings,
    get_current_user,
    hash_password,
    verify_password,
)
from app.config import Settings
from app.db.repository import SQLRepository, get_repository
from app.models.db import (
    AuthenticatedUser,
    AuthTokenResponse,
    LoginRequest,
    MeResponse,
    SignupRequest,
    UserProfile,
    UserProfileUpdate,
)

router = APIRouter(prefix="/api/v1", tags=["account"])


@router.post(
    "/auth/signup",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def signup(
    payload: SignupRequest,
    settings: Settings = Depends(get_app_settings),
    repo: SQLRepository = Depends(get_repository),
) -> AuthTokenResponse:
    """Register a new user account and immediately issue a signed JWT."""
    existing = repo.get_user_by_email(payload.email)
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    profile = repo.create_user(
        email=payload.email,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
    )
    token = create_access_token(
        user_id=profile.id,
        email=profile.email,
        display_name=profile.display_name,
        settings=settings,
    )
    return AuthTokenResponse(access_token=token, user=profile)


@router.post("/auth/login", response_model=AuthTokenResponse)
def login(
    payload: LoginRequest,
    settings: Settings = Depends(get_app_settings),
    repo: SQLRepository = Depends(get_repository),
) -> AuthTokenResponse:
    """Verify email and password and return a fresh signed JWT."""
    user_row = repo.get_user_by_email(payload.email)
    if user_row is None or not verify_password(payload.password, user_row.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    profile = repo.get_profile(
        AuthenticatedUser(
            id=user_row.id,
            email=user_row.email,
            display_name=user_row.display_name,
        )
    )
    assert profile is not None
    token = create_access_token(
        user_id=profile.id,
        email=profile.email,
        display_name=profile.display_name,
        settings=settings,
    )
    return AuthTokenResponse(access_token=token, user=profile)


@router.get("/me", response_model=MeResponse)
def get_me(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: SQLRepository = Depends(get_repository),
) -> MeResponse:
    """Return the signed-in user's identity and profile."""
    profile = repo.get_profile(user)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")
    return MeResponse(
        user_id=user.id,
        email=user.email,
        is_dev_user=user.is_dev_user,
        profile=profile,
    )


@router.patch("/me", response_model=UserProfile)
def update_me(
    patch: UserProfileUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: SQLRepository = Depends(get_repository),
) -> UserProfile:
    """Update display name or data retention settings for the signed-in user."""
    profile = repo.update_profile(user, patch)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")
    return profile


@router.delete("/me")
def delete_my_account(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: SQLRepository = Depends(get_repository),
) -> dict[str, object]:
    """Permanently delete the user account and all saved templates/history."""
    summary = repo.delete_user_account(user)
    return {"status": "deleted", "user_id": user.id, "summary": summary}
