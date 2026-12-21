"""Authenticated, user-scoped CRUD endpoints for optional research templates."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import get_current_user
from app.db.repository import DataRepository, get_repository
from app.models.db import (
    AuthenticatedUser,
    TemplateCreate,
    TemplateRecord,
    TemplateUpdate,
)

router = APIRouter(prefix="/api/v1/templates", tags=["templates"])


@router.get("", response_model=list[TemplateRecord])
def list_templates(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: DataRepository = Depends(get_repository),
) -> list[TemplateRecord]:
    return repo.list_templates(user)


@router.post("", response_model=TemplateRecord, status_code=status.HTTP_201_CREATED)
def create_template(
    payload: TemplateCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: DataRepository = Depends(get_repository),
) -> TemplateRecord:
    return repo.create_template(user, payload)


@router.get("/{template_id}", response_model=TemplateRecord)
def get_template(
    template_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: DataRepository = Depends(get_repository),
) -> TemplateRecord:
    record = repo.get_template(user, template_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Template not found.",
        )
    return record


@router.patch("/{template_id}", response_model=TemplateRecord)
def update_template(
    template_id: str,
    patch: TemplateUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: DataRepository = Depends(get_repository),
) -> TemplateRecord:
    record = repo.update_template(user, template_id, patch)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Template not found.",
        )
    return record


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(
    template_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: DataRepository = Depends(get_repository),
) -> None:
    deleted = repo.delete_template(user, template_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Template not found.",
        )
