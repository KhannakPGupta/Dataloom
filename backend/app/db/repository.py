"""User-scoped persistence repositories (InMemory for tests/offline dev, Supabase for live)."""

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Callable
from uuid import uuid4

import httpx
from fastapi import HTTPException, Request, status

from app.config import Settings
from app.models.db import (
    AuthenticatedUser,
    TemplateCreate,
    TemplateRecord,
    TemplateUpdate,
    UserProfile,
    UserProfileUpdate,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DataRepository(ABC):
    """Contract enforcing user-ownership on every persistence operation."""

    @abstractmethod
    def get_or_create_profile(self, user: AuthenticatedUser) -> UserProfile:
        raise NotImplementedError

    @abstractmethod
    def update_profile(
        self, user: AuthenticatedUser, patch: UserProfileUpdate
    ) -> UserProfile:
        raise NotImplementedError

    @abstractmethod
    def delete_user_data(self, user: AuthenticatedUser) -> dict[str, int]:
        raise NotImplementedError

    @abstractmethod
    def list_templates(self, user: AuthenticatedUser) -> list[TemplateRecord]:
        raise NotImplementedError

    @abstractmethod
    def create_template(
        self, user: AuthenticatedUser, payload: TemplateCreate
    ) -> TemplateRecord:
        raise NotImplementedError

    @abstractmethod
    def get_template(
        self, user: AuthenticatedUser, template_id: str
    ) -> TemplateRecord | None:
        raise NotImplementedError

    @abstractmethod
    def update_template(
        self, user: AuthenticatedUser, template_id: str, patch: TemplateUpdate
    ) -> TemplateRecord | None:
        raise NotImplementedError

    @abstractmethod
    def delete_template(self, user: AuthenticatedUser, template_id: str) -> bool:
        raise NotImplementedError


class InMemoryRepository(DataRepository):
    """Offline development & test repository with strict per-user ownership checks."""

    def __init__(self) -> None:
        self._profiles: dict[str, UserProfile] = {}
        self._templates: dict[str, TemplateRecord] = {}

    def get_or_create_profile(self, user: AuthenticatedUser) -> UserProfile:
        profile = self._profiles.get(user.id)
        if profile is None:
            now = _utcnow()
            default_name = (
                user.email.split("@")[0] if user.email and "@" in user.email else "User"
            )
            profile = UserProfile(
                id=user.id,
                email=user.email,
                display_name=default_name,
                retention_days=90,
                created_at=now,
                updated_at=now,
            )
            self._profiles[user.id] = profile
        return profile

    def update_profile(
        self, user: AuthenticatedUser, patch: UserProfileUpdate
    ) -> UserProfile:
        current = self.get_or_create_profile(user)
        updates = patch.model_dump(exclude_unset=True)
        updated = current.model_copy(update={**updates, "updated_at": _utcnow()})
        self._profiles[user.id] = updated
        return updated

    def delete_user_data(self, user: AuthenticatedUser) -> dict[str, int]:
        deleted_templates = 0
        for tid in list(self._templates.keys()):
            if self._templates[tid].user_id == user.id:
                del self._templates[tid]
                deleted_templates += 1

        deleted_profile = 1 if self._profiles.pop(user.id, None) is not None else 0
        return {
            "templates_deleted": deleted_templates,
            "profiles_deleted": deleted_profile,
        }

    def list_templates(self, user: AuthenticatedUser) -> list[TemplateRecord]:
        items = [t for t in self._templates.values() if t.user_id == user.id]
        items.sort(key=lambda item: item.updated_at, reverse=True)
        return items

    def create_template(
        self, user: AuthenticatedUser, payload: TemplateCreate
    ) -> TemplateRecord:
        now = _utcnow()
        record = TemplateRecord(
            id=str(uuid4()),
            user_id=user.id,
            name=payload.name,
            description=payload.description,
            objective_template=payload.objective_template,
            schema_def=payload.schema_def,
            created_at=now,
            updated_at=now,
        )
        self._templates[record.id] = record
        return record

    def get_template(
        self, user: AuthenticatedUser, template_id: str
    ) -> TemplateRecord | None:
        record = self._templates.get(template_id)
        if record is None or record.user_id != user.id:
            return None
        return record

    def update_template(
        self, user: AuthenticatedUser, template_id: str, patch: TemplateUpdate
    ) -> TemplateRecord | None:
        record = self.get_template(user, template_id)
        if record is None:
            return None
        updates = patch.model_dump(exclude_unset=True)
        updated = record.model_copy(update={**updates, "updated_at": _utcnow()})
        self._templates[template_id] = updated
        return updated

    def delete_template(self, user: AuthenticatedUser, template_id: str) -> bool:
        record = self.get_template(user, template_id)
        if record is None:
            return False
        del self._templates[template_id]
        return True


class SupabaseRepository(DataRepository):
    """Supabase PostgREST repository forwarding the user's JWT so Postgres RLS applies."""

    def __init__(
        self,
        settings: Settings,
        http_client_factory: Callable[[], httpx.Client] | None = None,
    ) -> None:
        self._base_url = f"{settings.supabase_url.rstrip('/')}/rest/v1"
        self._anon_key = settings.supabase_anon_key
        self._client_factory = http_client_factory

    def _headers(self, user: AuthenticatedUser, prefer: str | None = None) -> dict[str, str]:
        headers = {
            "apikey": self._anon_key,
            "Authorization": f"Bearer {user.access_token}",
            "Content-Type": "application/json",
        }
        if prefer:
            headers["Prefer"] = prefer
        return headers

    def _request(
        self,
        method: str,
        path: str,
        user: AuthenticatedUser,
        *,
        params: dict[str, str] | None = None,
        json_body: dict | None = None,
        prefer: str | None = None,
    ) -> httpx.Response:
        url = f"{self._base_url}/{path.lstrip('/')}"
        headers = self._headers(user, prefer=prefer)
        client = (
            self._client_factory()
            if self._client_factory is not None
            else httpx.Client(timeout=15.0)
        )
        try:
            response = client.request(
                method, url, headers=headers, params=params, json=json_body
            )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database service is currently unreachable.",
            ) from exc
        finally:
            client.close()

        if response.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Supabase storage request failed ({response.status_code}).",
            )
        return response

    def get_or_create_profile(self, user: AuthenticatedUser) -> UserProfile:
        resp = self._request(
            "GET",
            "profiles",
            user,
            params={"id": f"eq.{user.id}", "select": "*"},
        )
        rows = resp.json()
        if rows:
            return UserProfile.model_validate(rows[0])

        default_name = (
            user.email.split("@")[0] if user.email and "@" in user.email else "User"
        )
        created = self._request(
            "POST",
            "profiles",
            user,
            json_body={
                "id": user.id,
                "email": user.email,
                "display_name": default_name,
            },
            prefer="return=representation",
        )
        return UserProfile.model_validate(created.json()[0])

    def update_profile(
        self, user: AuthenticatedUser, patch: UserProfileUpdate
    ) -> UserProfile:
        self.get_or_create_profile(user)
        updates = patch.model_dump(exclude_unset=True)
        if not updates:
            return self.get_or_create_profile(user)
        resp = self._request(
            "PATCH",
            "profiles",
            user,
            params={"id": f"eq.{user.id}"},
            json_body=updates,
            prefer="return=representation",
        )
        return UserProfile.model_validate(resp.json()[0])

    def delete_user_data(self, user: AuthenticatedUser) -> dict[str, int]:
        counts: dict[str, int] = {}
        for table in ("templates", "exports", "dataset_records", "datasets", "task_pages", "research_tasks"):
            resp = self._request(
                "DELETE",
                table,
                user,
                params={"user_id": f"eq.{user.id}"},
                prefer="return=representation",
            )
            counts[f"{table}_deleted"] = len(resp.json())

        prof_resp = self._request(
            "DELETE",
            "profiles",
            user,
            params={"id": f"eq.{user.id}"},
            prefer="return=representation",
        )
        counts["profiles_deleted"] = len(prof_resp.json())
        return counts

    def list_templates(self, user: AuthenticatedUser) -> list[TemplateRecord]:
        resp = self._request(
            "GET",
            "templates",
            user,
            params={
                "user_id": f"eq.{user.id}",
                "order": "updated_at.desc",
                "select": "*",
            },
        )
        return [TemplateRecord.model_validate(row) for row in resp.json()]

    def create_template(
        self, user: AuthenticatedUser, payload: TemplateCreate
    ) -> TemplateRecord:
        resp = self._request(
            "POST",
            "templates",
            user,
            json_body={
                "user_id": user.id,
                "name": payload.name,
                "description": payload.description,
                "objective_template": payload.objective_template,
                "schema_def": payload.schema_def,
            },
            prefer="return=representation",
        )
        return TemplateRecord.model_validate(resp.json()[0])

    def get_template(
        self, user: AuthenticatedUser, template_id: str
    ) -> TemplateRecord | None:
        resp = self._request(
            "GET",
            "templates",
            user,
            params={
                "id": f"eq.{template_id}",
                "user_id": f"eq.{user.id}",
                "select": "*",
            },
        )
        rows = resp.json()
        return TemplateRecord.model_validate(rows[0]) if rows else None

    def update_template(
        self, user: AuthenticatedUser, template_id: str, patch: TemplateUpdate
    ) -> TemplateRecord | None:
        updates = patch.model_dump(exclude_unset=True)
        if not updates:
            return self.get_template(user, template_id)
        resp = self._request(
            "PATCH",
            "templates",
            user,
            params={"id": f"eq.{template_id}", "user_id": f"eq.{user.id}"},
            json_body=updates,
            prefer="return=representation",
        )
        rows = resp.json()
        return TemplateRecord.model_validate(rows[0]) if rows else None

    def delete_template(self, user: AuthenticatedUser, template_id: str) -> bool:
        resp = self._request(
            "DELETE",
            "templates",
            user,
            params={"id": f"eq.{template_id}", "user_id": f"eq.{user.id}"},
            prefer="return=representation",
        )
        return len(resp.json()) > 0


def get_repository(request: Request) -> DataRepository:
    """FastAPI dependency returning the app's configured DataRepository."""
    return request.app.state.repository
