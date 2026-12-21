"""SQLAlchemy user-scoped repository enforcing ownership on every database operation."""

from datetime import datetime, timezone

from fastapi import Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import ResearchHistoryORM, SavedWorkbookORM, TemplateORM, UserORM
from app.models.db import (
    AuthenticatedUser,
    ResearchHistoryEntry,
    SavedWorkbookMeta,
    SavedWorkbookRename,
    TemplateCreate,
    TemplateRecord,
    TemplateUpdate,
    UserProfile,
    UserProfileUpdate,
)

MAX_WORKBOOK_BYTES = 5 * 1024 * 1024  # 5 MB per saved .xlsx workbook (keeps free DB tiny)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _to_profile(row: UserORM) -> UserProfile:
    return UserProfile(
        id=row.id,
        email=row.email,
        display_name=row.display_name,
        retention_days=row.retention_days,
        created_at=_ensure_utc(row.created_at) or _utcnow(),
        updated_at=_ensure_utc(row.updated_at) or _utcnow(),
    )


def _to_template(row: TemplateORM) -> TemplateRecord:
    return TemplateRecord(
        id=row.id,
        user_id=row.user_id,
        name=row.name,
        description=row.description,
        objective_template=row.objective_template,
        schema_def=row.schema_def or {},
        created_at=_ensure_utc(row.created_at) or _utcnow(),
        updated_at=_ensure_utc(row.updated_at) or _utcnow(),
    )


def _to_history(row: ResearchHistoryORM) -> ResearchHistoryEntry:
    return ResearchHistoryEntry(
        id=row.id,
        user_id=row.user_id,
        domain=row.domain,
        start_url=row.start_url,
        objective=row.objective,
        status=row.status,
        pages_visited=row.pages_visited,
        records_extracted=row.records_extracted,
        export_filename=row.export_filename,
        error_summary=row.error_summary,
        created_at=_ensure_utc(row.created_at) or _utcnow(),
        completed_at=_ensure_utc(row.completed_at),
    )


def _to_workbook_meta(row: SavedWorkbookORM) -> SavedWorkbookMeta:
    return SavedWorkbookMeta(
        id=row.id,
        user_id=row.user_id,
        name=row.name,
        filename=row.filename,
        objective=row.objective,
        domains=list(row.domains or []),
        primary_sheet=row.primary_sheet,
        schema_def=row.schema_def or {},
        record_count=row.record_count,
        file_size_bytes=row.file_size_bytes,
        created_at=_ensure_utc(row.created_at) or _utcnow(),
        updated_at=_ensure_utc(row.updated_at) or _utcnow(),
    )


class SQLRepository:
    """User-scoped persistence backed by SQLAlchemy (SQLite locally, Neon Postgres on deploy)."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    # --- Users & Profiles ---

    def get_user_by_email(self, email: str) -> UserORM | None:
        normalized = email.strip().lower()
        with self._session_factory() as session:
            return session.scalar(select(UserORM).where(UserORM.email == normalized))

    def get_user_by_id(self, user_id: str) -> UserORM | None:
        with self._session_factory() as session:
            return session.get(UserORM, user_id)

    def create_user(
        self,
        *,
        email: str,
        password_hash: str,
        display_name: str | None = None,
        user_id: str | None = None,
    ) -> UserProfile:
        normalized = email.strip().lower()
        name = (display_name or normalized.split("@")[0]).strip()
        with self._session_factory() as session:
            row = UserORM(
                email=normalized,
                password_hash=password_hash,
                display_name=name,
            )
            if user_id:
                row.id = user_id
            session.add(row)
            session.commit()
            session.refresh(row)
            return _to_profile(row)

    def get_or_create_dev_user(
        self, *, user_id: str, email: str, display_name: str
    ) -> UserProfile:
        with self._session_factory() as session:
            row = session.get(UserORM, user_id)
            if row is not None:
                return _to_profile(row)
            row = UserORM(
                id=user_id,
                email=email,
                password_hash="!dev-bypass-user",
                display_name=display_name,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return _to_profile(row)

    def get_profile(self, user: AuthenticatedUser) -> UserProfile | None:
        with self._session_factory() as session:
            row = session.get(UserORM, user.id)
            return _to_profile(row) if row is not None else None

    def update_profile(
        self, user: AuthenticatedUser, patch: UserProfileUpdate
    ) -> UserProfile | None:
        with self._session_factory() as session:
            row = session.get(UserORM, user.id)
            if row is None:
                return None
            updates = patch.model_dump(exclude_unset=True)
            for field, value in updates.items():
                setattr(row, field, value)
            row.updated_at = _utcnow()
            session.commit()
            session.refresh(row)
            return _to_profile(row)

    def delete_user_account(self, user: AuthenticatedUser) -> dict[str, int]:
        """Delete user account and cascade-delete all owned templates, workbooks, and history."""
        with self._session_factory() as session:
            templates_count = (
                session.execute(
                    delete(TemplateORM).where(TemplateORM.user_id == user.id)
                ).rowcount
                or 0
            )
            workbooks_count = (
                session.execute(
                    delete(SavedWorkbookORM).where(SavedWorkbookORM.user_id == user.id)
                ).rowcount
                or 0
            )
            history_count = (
                session.execute(
                    delete(ResearchHistoryORM).where(ResearchHistoryORM.user_id == user.id)
                ).rowcount
                or 0
            )
            user_count = (
                session.execute(delete(UserORM).where(UserORM.id == user.id)).rowcount or 0
            )
            session.commit()
            return {
                "users_deleted": user_count,
                "templates_deleted": templates_count,
                "workbooks_deleted": workbooks_count,
                "history_deleted": history_count,
            }

    # --- Templates (User-Scoped) ---

    def list_templates(self, user: AuthenticatedUser) -> list[TemplateRecord]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(TemplateORM)
                .where(TemplateORM.user_id == user.id)
                .order_by(TemplateORM.updated_at.desc())
            ).all()
            return [_to_template(r) for r in rows]

    def create_template(
        self, user: AuthenticatedUser, payload: TemplateCreate
    ) -> TemplateRecord:
        with self._session_factory() as session:
            row = TemplateORM(
                user_id=user.id,
                name=payload.name,
                description=payload.description,
                objective_template=payload.objective_template,
                schema_def=payload.schema_def,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return _to_template(row)

    def get_template(
        self, user: AuthenticatedUser, template_id: str
    ) -> TemplateRecord | None:
        with self._session_factory() as session:
            row = session.scalar(
                select(TemplateORM).where(
                    TemplateORM.id == template_id,
                    TemplateORM.user_id == user.id,
                )
            )
            return _to_template(row) if row is not None else None

    def update_template(
        self, user: AuthenticatedUser, template_id: str, patch: TemplateUpdate
    ) -> TemplateRecord | None:
        with self._session_factory() as session:
            row = session.scalar(
                select(TemplateORM).where(
                    TemplateORM.id == template_id,
                    TemplateORM.user_id == user.id,
                )
            )
            if row is None:
                return None
            for field, value in patch.model_dump(exclude_unset=True).items():
                setattr(row, field, value)
            row.updated_at = _utcnow()
            session.commit()
            session.refresh(row)
            return _to_template(row)

    def delete_template(self, user: AuthenticatedUser, template_id: str) -> bool:
        with self._session_factory() as session:
            deleted = (
                session.execute(
                    delete(TemplateORM).where(
                        TemplateORM.id == template_id,
                        TemplateORM.user_id == user.id,
                    )
                ).rowcount
                or 0
            )
            session.commit()
            return deleted > 0

    # --- Lightweight Research History (Metadata Only) ---

    def upsert_history_summary(
        self,
        *,
        task_id: str,
        user_id: str,
        domain: str,
        start_url: str,
        objective: str,
        status: str,
        pages_visited: int,
        records_extracted: int,
        export_filename: str | None = None,
        error_summary: str | None = None,
        completed_at: datetime | None = None,
    ) -> ResearchHistoryEntry:
        with self._session_factory() as session:
            row = session.scalar(
                select(ResearchHistoryORM).where(
                    ResearchHistoryORM.id == task_id,
                    ResearchHistoryORM.user_id == user_id,
                )
            )
            if row is None:
                row = ResearchHistoryORM(
                    id=task_id,
                    user_id=user_id,
                    domain=domain,
                    start_url=start_url,
                    objective=objective,
                    status=status,
                    pages_visited=pages_visited,
                    records_extracted=records_extracted,
                    export_filename=export_filename,
                    error_summary=error_summary,
                    completed_at=completed_at,
                )
                session.add(row)
            else:
                row.status = status
                row.pages_visited = pages_visited
                row.records_extracted = records_extracted
                if export_filename is not None:
                    row.export_filename = export_filename
                row.error_summary = error_summary
                row.completed_at = completed_at
            session.commit()
            session.refresh(row)
            return _to_history(row)

    def list_history(self, user: AuthenticatedUser) -> list[ResearchHistoryEntry]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(ResearchHistoryORM)
                .where(ResearchHistoryORM.user_id == user.id)
                .order_by(ResearchHistoryORM.created_at.desc())
            ).all()
            return [_to_history(r) for r in rows]

    def delete_history_entry(self, user: AuthenticatedUser, history_id: str) -> bool:
        with self._session_factory() as session:
            deleted = (
                session.execute(
                    delete(ResearchHistoryORM).where(
                        ResearchHistoryORM.id == history_id,
                        ResearchHistoryORM.user_id == user.id,
                    )
                ).rowcount
                or 0
            )
            session.commit()
            return deleted > 0

    # --- Saved Excel Workbooks (User-Scoped, Continue-Later Ready) ---

    def list_workbooks(self, user: AuthenticatedUser) -> list[SavedWorkbookMeta]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(SavedWorkbookORM)
                .where(SavedWorkbookORM.user_id == user.id)
                .order_by(SavedWorkbookORM.updated_at.desc())
            ).all()
            return [_to_workbook_meta(r) for r in rows]

    def get_workbook_with_bytes(
        self, user: AuthenticatedUser, workbook_id: str
    ) -> tuple[SavedWorkbookMeta, bytes] | None:
        with self._session_factory() as session:
            row = session.scalar(
                select(SavedWorkbookORM).where(
                    SavedWorkbookORM.id == workbook_id,
                    SavedWorkbookORM.user_id == user.id,
                )
            )
            if row is None:
                return None
            return _to_workbook_meta(row), bytes(row.xlsx_bytes)

    def save_or_update_workbook(
        self,
        *,
        user: AuthenticatedUser,
        name: str,
        filename: str,
        objective: str,
        domains: list[str],
        primary_sheet: str,
        schema_def: dict,
        record_count: int,
        xlsx_bytes: bytes,
        workbook_id: str | None = None,
    ) -> SavedWorkbookMeta:
        if len(xlsx_bytes) > MAX_WORKBOOK_BYTES:
            raise ValueError(
                f"Workbook exceeds maximum stored size ({MAX_WORKBOOK_BYTES // (1024 * 1024)} MB)."
            )

        clean_domains = list(dict.fromkeys(d.strip() for d in domains if d and d.strip()))
        with self._session_factory() as session:
            row: SavedWorkbookORM | None = None
            if workbook_id:
                row = session.scalar(
                    select(SavedWorkbookORM).where(
                        SavedWorkbookORM.id == workbook_id,
                        SavedWorkbookORM.user_id == user.id,
                    )
                )
            if row is None:
                row = SavedWorkbookORM(
                    user_id=user.id,
                    name=name,
                    filename=filename,
                    objective=objective,
                    domains=clean_domains,
                    primary_sheet=primary_sheet,
                    schema_def=schema_def,
                    record_count=record_count,
                    file_size_bytes=len(xlsx_bytes),
                    xlsx_bytes=xlsx_bytes,
                )
                session.add(row)
            else:
                merged_domains = list(
                    dict.fromkeys([*(row.domains or []), *clean_domains])
                )
                row.name = name
                row.filename = filename
                row.objective = objective
                row.domains = merged_domains
                row.primary_sheet = primary_sheet
                row.schema_def = schema_def
                row.record_count = record_count
                row.file_size_bytes = len(xlsx_bytes)
                row.xlsx_bytes = xlsx_bytes
                row.updated_at = _utcnow()

            session.commit()
            session.refresh(row)
            return _to_workbook_meta(row)

    def rename_workbook(
        self, user: AuthenticatedUser, workbook_id: str, patch: SavedWorkbookRename
    ) -> SavedWorkbookMeta | None:
        with self._session_factory() as session:
            row = session.scalar(
                select(SavedWorkbookORM).where(
                    SavedWorkbookORM.id == workbook_id,
                    SavedWorkbookORM.user_id == user.id,
                )
            )
            if row is None:
                return None
            if patch.name is not None:
                row.name = patch.name.strip()
            if patch.filename is not None:
                fname = patch.filename.strip()
                row.filename = fname if fname.lower().endswith(".xlsx") else f"{fname}.xlsx"
            row.updated_at = _utcnow()
            session.commit()
            session.refresh(row)
            return _to_workbook_meta(row)

    def delete_workbook(self, user: AuthenticatedUser, workbook_id: str) -> bool:
        with self._session_factory() as session:
            deleted = (
                session.execute(
                    delete(SavedWorkbookORM).where(
                        SavedWorkbookORM.id == workbook_id,
                        SavedWorkbookORM.user_id == user.id,
                    )
                ).rowcount
                or 0
            )
            session.commit()
            return deleted > 0


def get_repository(request: Request) -> SQLRepository:
    """FastAPI dependency returning the app's configured SQLRepository."""
    return request.app.state.repository
