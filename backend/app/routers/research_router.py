"""Stateless zero-storage API routes for Dataloom's autonomous website research engine."""

import logging
import re

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import Response

logger = logging.getLogger(__name__)
_KEY_REDACT_RE = re.compile(r"AIza[0-9A-Za-z_\-]{10,}")


def _raise_friendly_ai_error(exc: Exception) -> None:
    """Log full traceback server-side and return an actionable, key-safe error to the extension."""
    logger.exception("AI research call failed: %s", exc)
    raw = _KEY_REDACT_RE.sub("[REDACTED_KEY]", str(exc)).strip()
    low = raw.lower()

    if any(tok in low for tok in ("429", "resource_exhausted", "quota", "rate limit")):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Google Gemini free-tier quota is temporarily busy. Wait ~30 seconds, "
                "or paste your own free Gemini API key in Extension Settings to continue immediately."
            ),
        ) from exc

    if any(tok in low for tok in ("api_key_invalid", "api key not valid", "401", "403", "permission_denied")):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "Gemini API key was rejected by Google AI Studio. Check GEMINI_API_KEY on Render "
                "or enter a valid key in Extension Settings."
            ),
        ) from exc

    if "404" in low and "model" in low:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Configured Gemini model is unavailable: {raw[:220]}",
        ) from exc

    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail=f"AI engine error: {raw[:260] or exc.__class__.__name__}",
    ) from exc

from app.config import Settings
from app.engine.llm_client import build_llm_client
from app.engine.orchestrator import ResearchOrchestrator
from app.export.exporters import (
    ExportFormat,
    build_csv_bytes,
    build_default_filename,
    build_json_bytes,
    build_xlsx_bytes,
)
from app.models.research import (
    ExtractedRecord,
    PlanResearchRequest,
    RecordUpdateRequest,
    StepBatchRequest,
    StepResearchRequest,
    StepResearchResponse,
    TaskSessionState,
    UpdateTaskConfigRequest,
)
from app.rate_limit import InMemoryRateLimiter

router = APIRouter(prefix="/api/v1/research", tags=["research"])


def get_orchestrator(request: Request) -> ResearchOrchestrator:
    return request.app.state.orchestrator


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_rate_limiter(request: Request) -> InMemoryRateLimiter:
    return request.app.state.rate_limiter


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post("/plan", response_model=TaskSessionState, status_code=status.HTTP_201_CREATED)
def plan_research_task(
    payload: PlanResearchRequest,
    request: Request,
    x_user_gemini_key: str | None = Header(default=None, alias="X-User-Gemini-Key"),
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
    settings: Settings = Depends(get_app_settings),
    rate_limiter: InMemoryRateLimiter = Depends(get_rate_limiter),
) -> TaskSessionState:
    """Analyze the current website + user objective and return an editable plan & schema."""
    custom_key = (x_user_gemini_key or "").strip()

    # Protect the server's shared free-tier Gemini key with per-IP rate limiting.
    # Users supplying their own Gemini key bypass the shared pool limit cleanly.
    if not custom_key:
        allowed, retry_after = rate_limiter.check_and_record(_client_ip(request))
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Shared free quota limit reached. Try again in {retry_after}s, "
                    "or paste your own free Gemini API key in Extension Settings to continue immediately."
                ),
                headers={"Retry-After": str(retry_after)},
            )

    try:
        llm_override = (
            build_llm_client(settings, override_api_key=custom_key) if custom_key else None
        )
        return orchestrator.create_plan(
            objective=payload.objective,
            initial_page=payload.initial_page,
            limits=payload.limits,
            llm_override=llm_override,
            supports_batch=payload.supports_batch,
            batch_size=payload.batch_size,
        )
    except HTTPException:
        raise
    except Exception as exc:
        _raise_friendly_ai_error(exc)
        raise  # pragma: no cover


@router.get("/{task_id}", response_model=TaskSessionState)
def get_research_task(
    task_id: str,
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> TaskSessionState:
    state = orchestrator.get_task(task_id)
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found or already forgotten.",
        )
    return state


@router.patch("/{task_id}/config", response_model=TaskSessionState)
def update_task_config(
    task_id: str,
    payload: UpdateTaskConfigRequest,
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> TaskSessionState:
    """Allow the user to edit columns/schema before or during a run."""
    state = orchestrator.update_config(
        task_id=task_id,
        schema_def=payload.schema_def,
        limits=payload.limits,
    )
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found or already forgotten.",
        )
    return state


@router.post("/{task_id}/start", response_model=StepResearchResponse)
def start_research_task(
    task_id: str,
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> StepResearchResponse:
    try:
        result = orchestrator.start_task(task_id)
    except Exception as exc:
        _raise_friendly_ai_error(exc)
        raise  # pragma: no cover
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found or already forgotten.",
        )
    state, next_action = result
    return StepResearchResponse(task=state, next_action=next_action)


@router.post("/{task_id}/step", response_model=StepResearchResponse)
def submit_research_step(
    task_id: str,
    payload: StepResearchRequest,
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> StepResearchResponse:
    """Process one captured page snapshot and receive the next safe browser action."""
    try:
        result = orchestrator.process_step(
            task_id=task_id,
            page=payload.page,
            requested_url=payload.requested_url,
            page_error=payload.page_error,
            failed_url=payload.failed_url,
        )
    except Exception as exc:
        _raise_friendly_ai_error(exc)
        raise  # pragma: no cover
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found or already forgotten.",
        )
    state, next_action = result
    return StepResearchResponse(task=state, next_action=next_action)


@router.post("/{task_id}/step-batch", response_model=StepResearchResponse)
def submit_research_step_batch(
    task_id: str,
    payload: StepBatchRequest,
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> StepResearchResponse:
    """Process a parallel batch of fetched pages in one round-trip for 1,000s-of-rows speed."""
    try:
        result = orchestrator.process_batch(task_id=task_id, items=payload.items)
    except Exception as exc:
        _raise_friendly_ai_error(exc)
        raise  # pragma: no cover
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found or already forgotten.",
        )
    state, next_action = result
    return StepResearchResponse(task=state, next_action=next_action)


@router.post("/{task_id}/pause", response_model=TaskSessionState)
def pause_research_task(
    task_id: str,
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> TaskSessionState:
    state = orchestrator.pause_task(task_id)
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found or already forgotten.",
        )
    return state


@router.post("/{task_id}/resume", response_model=StepResearchResponse)
def resume_research_task(
    task_id: str,
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> StepResearchResponse:
    result = orchestrator.resume_task(task_id)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found or already forgotten.",
        )
    state, next_action = result
    return StepResearchResponse(task=state, next_action=next_action)


@router.post("/{task_id}/stop", response_model=TaskSessionState)
def stop_research_task(
    task_id: str,
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> TaskSessionState:
    state = orchestrator.stop_task(task_id)
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found or already forgotten.",
        )
    return state


@router.post("/{task_id}/retry-failed", response_model=StepResearchResponse)
def retry_failed_pages(
    task_id: str,
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> StepResearchResponse:
    result = orchestrator.retry_failed_pages(task_id)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found or already forgotten.",
        )
    state, next_action = result
    return StepResearchResponse(task=state, next_action=next_action)


@router.patch("/{task_id}/records/{record_id}", response_model=ExtractedRecord)
def update_extracted_record(
    task_id: str,
    record_id: str,
    payload: RecordUpdateRequest,
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> ExtractedRecord:
    """Allow the user to review and correct extracted values before Excel export."""
    updated = orchestrator.update_record(
        task_id=task_id,
        record_id=record_id,
        patch_data=payload.data,
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Record or research session not found.",
        )
    return updated


@router.delete(
    "/{task_id}/records/{record_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_extracted_record(
    task_id: str,
    record_id: str,
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> None:
    deleted = orchestrator.delete_record(task_id=task_id, record_id=record_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Record or research session not found.",
        )


@router.get("/{task_id}/export")
def export_research_task(
    task_id: str,
    format: ExportFormat = Query(default="xlsx"),
    filename: str | None = Query(default=None),
    auto_forget: bool = Query(default=False),
    include_images: bool = Query(default=False),
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> Response:
    """Generate and stream .xlsx, .csv, or .json for immediate local computer download."""
    state = orchestrator.get_task(task_id)
    if state is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found or already forgotten.",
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
        "ai_calls_used": state.stats.ai_calls_used,
        "blueprint_hits": state.stats.blueprint_hits,
        "ai_provider": state.ai_disclosure.provider,
        "notice": state.notice or "",
    }

    if format == "xlsx":
        content = build_xlsx_bytes(
            schema=state.schema_def,
            records=state.records,
            summary_meta=summary_meta,
            include_images=include_images,
        )
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif format == "csv":
        content = build_csv_bytes(
            schema=state.schema_def,
            records=state.records,
            include_images=include_images,
        )
        media_type = "text/csv; charset=utf-8"
    else:
        content = build_json_bytes(
            schema=state.schema_def,
            records=state.records,
            summary_meta=summary_meta,
        )
        media_type = "application/json; charset=utf-8"

    if auto_forget:
        orchestrator.clear_task_session(task_id)

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{out_filename}"',
            "X-Dataloom-Storage": "none",
            "X-Dataloom-Forgotten": "true" if auto_forget else "false",
        },
    )


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def clear_ephemeral_task(
    task_id: str,
    orchestrator: ResearchOrchestrator = Depends(get_orchestrator),
) -> None:
    """Immediately forget an active ephemeral research session from server memory."""
    cleared = orchestrator.clear_task_session(task_id)
    if not cleared:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research session not found or already forgotten.",
        )
