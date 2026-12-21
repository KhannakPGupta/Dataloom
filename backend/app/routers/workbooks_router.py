"""Authenticated routes for user-saved Excel (.xlsx) workbooks (preview, re-download, continue later)."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response

from app.auth import get_current_user
from app.db.repository import SQLRepository, get_repository
from app.engine.orchestrator import ResearchOrchestrator
from app.export.exporters import (
    ExportFormat,
    build_csv_bytes,
    build_default_filename,
    build_json_bytes,
    build_xlsx_bytes,
    read_records_from_xlsx,
)
from app.models.db import (
    AuthenticatedUser,
    SavedWorkbookMeta,
    SavedWorkbookRename,
    SaveWorkbookFromTaskRequest,
)
from app.models.research import DatasetSchema

router = APIRouter(prefix="/api/v1/workbooks", tags=["workbooks"])


def _get_orchestrator(request: Request) -> ResearchOrchestrator:
    return request.app.state.orchestrator


@router.get("", response_model=list[SavedWorkbookMeta])
def list_saved_workbooks(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: SQLRepository = Depends(get_repository),
) -> list[SavedWorkbookMeta]:
    """List all Excel workbooks saved in the signed-in user's account."""
    return repo.list_workbooks(user)


@router.post(
    "/from-task/{task_id}",
    response_model=SavedWorkbookMeta,
    status_code=status.HTTP_201_CREATED,
)
def save_workbook_from_task(
    task_id: str,
    payload: SaveWorkbookFromTaskRequest | None = None,
    user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: ResearchOrchestrator = Depends(_get_orchestrator),
    repo: SQLRepository = Depends(get_repository),
) -> SavedWorkbookMeta:
    """Save (or update when continuing) a task's formatted .xlsx workbook to the user's account."""
    state = orchestrator.get_task(user, task_id)
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )

    opts = payload or SaveWorkbookFromTaskRequest()
    target_wb_id = opts.workbook_id or state.continue_workbook_id
    name = (opts.name or state.schema_def.dataset_name).strip()
    filename = build_default_filename(name, "xlsx", custom_filename=opts.filename)

    domains = [state.domain]
    if target_wb_id:
        existing = repo.get_workbook_with_bytes(user, target_wb_id)
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target workbook not found.",
            )
        domains = list(dict.fromkeys([*existing[0].domains, state.domain]))

    summary_meta = {
        "objective": state.objective,
        "domain": state.domain,
        "domains": domains,
        "pages_visited": state.stats.pages_visited,
        "pages_skipped": state.stats.pages_skipped,
        "ai_provider": state.ai_disclosure.provider,
        "notice": state.notice or "",
    }
    xlsx_bytes = build_xlsx_bytes(
        schema=state.schema_def,
        records=state.records,
        summary_meta=summary_meta,
    )

    try:
        saved = repo.save_or_update_workbook(
            user=user,
            name=name,
            filename=filename,
            objective=state.objective,
            domains=domains,
            primary_sheet=state.schema_def.primary_sheet,
            schema_def=state.schema_def.model_dump(),
            record_count=len(state.records),
            xlsx_bytes=xlsx_bytes,
            workbook_id=target_wb_id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        ) from exc

    orchestrator.record_export(user=user, task_id=task_id, filename=filename)
    return saved


@router.get("/{workbook_id}")
def get_workbook_preview(
    workbook_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: SQLRepository = Depends(get_repository),
) -> dict[str, Any]:
    """Return workbook metadata plus parsed rows read directly from the saved .xlsx file."""
    loaded = repo.get_workbook_with_bytes(user, workbook_id)
    if loaded is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Saved workbook not found.",
        )
    meta, xlsx_bytes = loaded
    schema = DatasetSchema.model_validate(meta.schema_def)
    records = read_records_from_xlsx(xlsx_bytes, schema)
    return {
        "workbook": meta.model_dump(mode="json"),
        "columns": [c.model_dump() for c in schema.columns],
        "records": [r.model_dump(mode="json") for r in records],
    }


@router.patch("/{workbook_id}", response_model=SavedWorkbookMeta)
def rename_saved_workbook(
    workbook_id: str,
    patch: SavedWorkbookRename,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: SQLRepository = Depends(get_repository),
) -> SavedWorkbookMeta:
    updated = repo.rename_workbook(user, workbook_id, patch)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Saved workbook not found.",
        )
    return updated


@router.get("/{workbook_id}/download")
def download_saved_workbook(
    workbook_id: str,
    format: ExportFormat = Query(default="xlsx"),
    user: AuthenticatedUser = Depends(get_current_user),
    repo: SQLRepository = Depends(get_repository),
) -> Response:
    """Re-download a saved .xlsx workbook (or convert on-the-fly to CSV / JSON)."""
    loaded = repo.get_workbook_with_bytes(user, workbook_id)
    if loaded is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Saved workbook not found.",
        )
    meta, xlsx_bytes = loaded
    out_filename = build_default_filename(meta.name, format, custom_filename=meta.filename)

    if format == "xlsx":
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{out_filename}"'},
        )

    schema = DatasetSchema.model_validate(meta.schema_def)
    records = read_records_from_xlsx(xlsx_bytes, schema)

    if format == "csv":
        content = build_csv_bytes(schema=schema, records=records)
        media_type = "text/csv; charset=utf-8"
    else:
        content = build_json_bytes(
            schema=schema,
            records=records,
            summary_meta={
                "objective": meta.objective,
                "domains": meta.domains,
                "workbook_id": meta.id,
            },
        )
        media_type = "application/json; charset=utf-8"

    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{out_filename}"'},
    )


@router.delete("/{workbook_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved_workbook(
    workbook_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: SQLRepository = Depends(get_repository),
) -> None:
    deleted = repo.delete_workbook(user, workbook_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Saved workbook not found.",
        )
