"""Core Pydantic models representing user profiles, templates, and auth payloads."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AuthenticatedUser(BaseModel):
    """Identity extracted from a verified Supabase JWT (or explicit local dev user)."""

    id: str
    email: str | None = None
    role: str = "authenticated"
    access_token: str = Field(default="", repr=False)
    is_dev_user: bool = False


class UserProfile(BaseModel):
    """User preferences and retention settings stored in `public.profiles`."""

    id: str
    email: str | None = None
    display_name: str | None = None
    retention_days: int = Field(default=90, ge=1, le=3650)
    created_at: datetime
    updated_at: datetime


class UserProfileUpdate(BaseModel):
    """Allowed fields a user can update on their own profile."""

    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    retention_days: int | None = Field(default=None, ge=1, le=3650)


class MeResponse(BaseModel):
    """Authenticated user identity paired with their persisted profile."""

    user_id: str
    email: str | None = None
    role: str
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
