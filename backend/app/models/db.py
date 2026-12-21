"""Pydantic models for built-in authentication, user profiles, templates, and lightweight history."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field


class AuthenticatedUser(BaseModel):
    """Identity extracted from a verified Dataloom JWT (or explicit local dev user)."""

    id: str
    email: str
    display_name: str
    is_dev_user: bool = False


class SignupRequest(BaseModel):
    """User registration payload."""

    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    display_name: str | None = Field(default=None, min_length=1, max_length=120)


class LoginRequest(BaseModel):
    """User login payload."""

    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserProfile(BaseModel):
    """Public user profile (never exposes password hash)."""

    id: str
    email: str
    display_name: str
    retention_days: int = Field(default=90, ge=1, le=3650)
    created_at: datetime
    updated_at: datetime


class AuthTokenResponse(BaseModel):
    """JWT access token returned on signup or login."""

    access_token: str
    token_type: str = "bearer"
    user: UserProfile


class UserProfileUpdate(BaseModel):
    """Allowed fields a user can update on their own profile."""

    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    retention_days: int | None = Field(default=None, ge=1, le=3650)


class MeResponse(BaseModel):
    """Authenticated user identity paired with their persisted profile."""

    user_id: str
    email: str
    is_dev_user: bool = False
    profile: UserProfile


class TemplateCreate(BaseModel):
    """Payload to save an optional reusable research template."""

    name: str = Field(..., min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=500)
    objective_template: str = Field(..., min_length=3, max_length=2000)
    schema_def: dict[str, Any] = Field(default_factory=dict)


class TemplateUpdate(BaseModel):
    """Partial update payload for a user-owned template."""

    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=500)
    objective_template: str | None = Field(default=None, min_length=3, max_length=2000)
    schema_def: dict[str, Any] | None = None


class TemplateRecord(BaseModel):
    """Persisted user-owned research template."""

    id: str
    user_id: str
    name: str
    description: str | None = None
    objective_template: str
    schema_def: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ResearchHistoryEntry(BaseModel):
    """Lightweight persisted summary of a research run (no heavy extracted rows stored)."""

    id: str
    user_id: str
    domain: str
    start_url: str
    objective: str
    status: str
    pages_visited: int
    records_extracted: int
    export_filename: str | None = None
    error_summary: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class SavedWorkbookMeta(BaseModel):
    """Metadata summary for a user-saved Excel (.xlsx) workbook (no raw bytes)."""

    id: str
    user_id: str
    name: str
    filename: str
    objective: str
    domains: list[str] = Field(default_factory=list)
    primary_sheet: str
    schema_def: dict[str, Any] = Field(default_factory=dict)
    record_count: int
    file_size_bytes: int
    created_at: datetime
    updated_at: datetime


class SavedWorkbookRename(BaseModel):
    """Rename a saved workbook or adjust its download filename."""

    name: str | None = Field(default=None, min_length=1, max_length=180)
    filename: str | None = Field(default=None, min_length=1, max_length=255)


class SaveWorkbookFromTaskRequest(BaseModel):
    """Optional overrides when saving a task's Excel workbook to the user's account."""

    name: str | None = Field(default=None, min_length=1, max_length=180)
    filename: str | None = Field(default=None, min_length=1, max_length=255)
    workbook_id: str | None = None
