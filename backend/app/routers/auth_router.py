"""Authenticated user profile and privacy-deletion endpoints."""

from fastapi import APIRouter, Depends

from app.auth import get_current_user
from app.db.repository import DataRepository, get_repository
from app.models.db import (
    AuthenticatedUser,
    MeResponse,
    UserProfile,
    UserProfileUpdate,
)

router = APIRouter(prefix="/api/v1", tags=["account"])


@router.get("/me", response_model=MeResponse)
def get_me(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: DataRepository = Depends(get_repository),
) -> MeResponse:
    """Return the signed-in user's identity and persisted profile."""
    profile = repo.get_or_create_profile(user)
    return MeResponse(
        user_id=user.id,
        email=user.email,
        role=user.role,
        is_dev_user=user.is_dev_user,
        profile=profile,
    )


@router.patch("/me", response_model=UserProfile)
def update_me(
    patch: UserProfileUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: DataRepository = Depends(get_repository),
) -> UserProfile:
    """Update display name or data retention settings for the signed-in user."""
    return repo.update_profile(user, patch)


@router.delete("/me/data")
def delete_my_data(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: DataRepository = Depends(get_repository),
) -> dict[str, object]:
    """Delete all saved research data belonging to the signed-in user."""
    summary = repo.delete_user_data(user)
    return {"status": "deleted", "user_id": user.id, "summary": summary}
