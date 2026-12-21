"""Authenticated API routes for Dataloom's autonomous website research engine."""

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
)
from app.models.db import AuthenticatedUser, ResearchHistoryEntry
from app.models.research import (
    ExtractedRecord,
    PlanResearchRequest,
    RecordUpdateRequest,
    StepResearchRequest,
    StepResearchResponse,
    TaskSessionState,
    UpdateTaskConfigRequest,
)

router = APIRouter(prefix="/api/v1/research", tags=["research"])


def get_orchestrator(request: Request) -> ResearchOrchestrator:
    return request.app.state.orchestrator


@router.get("/history", response_model=list[ResearchHistoryEntry])
def list_research_history(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: SQLRepository = Depends(get_repository),
) -> list[ResearchHistoryEntry]:
    """Return lightweight metadata summaries of the user's past research runs."""
    return repo.list_history(user)


@router.delete("/history/{history_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_research_history_entry(
    history_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: SQLRepository = Depends(get_repository),
) -> None:
    deleted = repo.delete_history_entry(user, history_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="History entry not found.",
        )


@router.post("/plan", response_model=TaskSessionState, status_code=status.HTTP_201_CREATED)
def plan_research_task(
    payload: PlanResearchRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> TaskSessionState:
    """Analyze the current website + user objective and return an editable plan & schema."""
    try:
        return orchestrator.create_plan(
            user=user,
            objective=payload.objective,
            initial_page=payload.initial_page,
            limits=payload.limits,
            continue_workbook_id=payload.continue_workbook_id,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get("/{task_id}", response_model=TaskSessionState)
def get_research_task(
    task_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> TaskSessionState:
    state = orchestrator.get_task(user, task_id)
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )
    return state


@router.patch("/{task_id}/config", response_model=TaskSessionState)
def update_task_config(
    task_id: str,
    payload: UpdateTaskConfigRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> TaskSessionState:
    """Allow the user to edit columns/schema or page/time limits before or during a run."""
    state = orchestrator.update_config(
        user=user,
        task_id=task_id,
        schema_def=payload.schema_def,
        limits=payload.limits,
    )
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )
    return state


@router.post("/{task_id}/start", response_model=StepResearchResponse)
def start_research_task(
    task_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> StepResearchResponse:
    result = orchestrator.start_task(user, task_id)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )
    state, next_action = result
    return StepResearchResponse(task=state, next_action=next_action)


@router.post("/{task_id}/step", response_model=StepResearchResponse)
def submit_research_step(
    task_id: str,
    payload: StepResearchRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> StepResearchResponse:
    """Process one captured page snapshot and receive the next safe browser action."""
    result = orchestrator.process_step(
        user=user,
        task_id=task_id,
        page=payload.page,
        page_error=payload.page_error,
        failed_url=payload.failed_url,
    )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )
    state, next_action = result
    return StepResearchResponse(task=state, next_action=next_action)


@router.post("/{task_id}/pause", response_model=TaskSessionState)
def pause_research_task(
    task_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> TaskSessionState:
    state = orchestrator.pause_task(user, task_id)
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )
    return state


@router.post("/{task_id}/resume", response_model=StepResearchResponse)
def resume_research_task(
    task_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> StepResearchResponse:
    result = orchestrator.resume_task(user, task_id)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )
    state, next_action = result
    return StepResearchResponse(task=state, next_action=next_action)


@router.post("/{task_id}/stop", response_model=TaskSessionState)
def stop_research_task(
    task_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> TaskSessionState:
    state = orchestrator.stop_task(user, task_id)
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )
    return state


@router.post("/{task_id}/retry-failed", response_model=StepResearchResponse)
def retry_failed_pages(
    task_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> StepResearchResponse:
    result = orchestrator.retry_failed_pages(user, task_id)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )
    state, next_action = result
    return StepResearchResponse(task=state, next_action=next_action)


@router.patch("/{task_id}/records/{record_id}", response_model=ExtractedRecord)
def update_extracted_record(
    task_id: str,
    record_id: str,
    payload: RecordUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> ExtractedRecord:
    """Allow the user to review and correct extracted values before Excel export."""
    updated = orchestrator.update_record(
        user=user,
        task_id=task_id,
        record_id=record_id,
        patch_data=payload.data,
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Record or task not found.",
        )
    return updated


@router.delete(
    "/{task_id}/records/{record_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_extracted_record(
    task_id: str,
    record_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> None:
    deleted = orchestrator.delete_record(
        user=user, task_id=task_id, record_id=record_id
    )
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Record or task not found.",
        )


@router.get("/{task_id}/export")
def export_research_task(
    task_id: str,
    format: ExportFormat = Query(default="xlsx"),
    filename: str | None = Query(default=None),
    save_to_account: bool = Query(default=False),
    user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
    repo: SQLRepository = Depends(get_repository),
) -> Response:
    """Generate and stream .xlsx, .csv, or .json for immediate local computer download."""
    state = orchestrator.get_task(user, task_id)
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )

    out_filename = build_default_filename(
        state.schema_def.dataset_name, format, custom_filename=filename
    )
    summary_meta = {
        "objective": state.objective,
        "domain": state.domain,
        "domains": [state.domain],
        "pages_visited": state.stats.pages_visited,
        "pages_skipped": state.stats.pages_skipped,
        "ai_provider": state.ai_disclosure.provider,
        "notice": state.notice or "",
    }

    extra_headers: dict[str, str] = {}
    if save_to_account:
        xlsx_filename = build_default_filename(
            state.schema_def.dataset_name, "xlsx", custom_filename=filename
        )
        xlsx_bytes = build_xlsx_bytes(
            schema=state.schema_def,
            records=state.records,
            summary_meta=summary_meta,
        )
        try:
            saved = repo.save_or_update_workbook(
                user=user,
                name=state.schema_def.dataset_name,
                filename=xlsx_filename,
                objective=state.objective,
                domains=[state.domain],
                primary_sheet=state.schema_def.primary_sheet,
                schema_def=state.schema_def.model_dump(),
                record_count=len(state.records),
                xlsx_bytes=xlsx_bytes,
                workbook_id=state.continue_workbook_id,
            )
            extra_headers["X-Dataloom-Workbook-Id"] = saved.id
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=str(exc),
            ) from exc
    else:
        xlsx_bytes = None

    if format == "xlsx":
        content = xlsx_bytes or build_xlsx_bytes(
            schema=state.schema_def,
            records=state.records,
            summary_meta=summary_meta,
        )
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif format == "csv":
        content = build_csv_bytes(schema=state.schema_def, records=state.records)
        media_type = "text/csv; charset=utf-8"
    else:
        content = build_json_bytes(
            schema=state.schema_def,
            records=state.records,
            summary_meta=summary_meta,
        )
        media_type = "application/json; charset=utf-8"

    orchestrator.record_export(user=user, task_id=task_id, filename=out_filename)
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{out_filename}"',
            **extra_headers,
        },
    )


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def clear_ephemeral_task(
    task_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> None:
    """Clear an active ephemeral research session from server memory."""
    cleared = orchestrator.clear_task_session(user, task_id)
    if not cleared:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )

