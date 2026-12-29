"""Domain-agnostic Pydantic schemas for Dataloom's autonomous research agent."""

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

ColumnType = Literal["text", "number", "currency", "date", "url", "list", "boolean"]
TaskStatus = Literal[
    "planning",
    "awaiting_approval",
    "running",
    "paused",
    "completed",
    "stopped",
    "failed",
]
BlockerType = Literal["none", "captcha", "login_wall", "paywall", "rate_limit"]
PageKind = Literal["home", "search", "listing", "detail", "irrelevant", "unknown"]
ActionType = Literal[
    "search",
    "click",
    "navigate",
    "batch_navigate",
    "paginate",
    "scroll",
    "pause_for_user",
    "finish",
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ColumnSchema(BaseModel):
    """One dynamically inferred (and user-editable) spreadsheet column."""

    key: str = Field(..., min_length=1, max_length=80)
    label: str = Field(..., min_length=1, max_length=120)
    type: ColumnType = "text"
    description: str = ""
    required: bool = False
    sheet_name: str = "Results"


class DatasetSchema(BaseModel):
    """Dynamic spreadsheet structure inferred from the user's objective."""

    dataset_name: str = Field(..., min_length=1, max_length=150)
    primary_sheet: str = "Results"
    columns: list[ColumnSchema] = Field(default_factory=list)
    related_sheets: list[str] = Field(default_factory=list)


class ResearchStepPlan(BaseModel):
    """One concise human-readable step in the previewed research plan."""

    step_number: int = Field(..., ge=1)
    action: str
    description: str


class ResearchPlan(BaseModel):
    """Dynamic multi-page research strategy generated before execution."""

    objective_summary: str
    target_entity: str
    topic_keywords: list[str] = Field(default_factory=list)
    inclusion_criteria: list[str] = Field(default_factory=list)
    exclusion_criteria: list[str] = Field(default_factory=list)
    suggested_search_queries: list[str] = Field(default_factory=list)
    strategy: Literal["site_search", "category_navigation", "direct_listing", "single_page"] = (
        "site_search"
    )
    steps: list[ResearchStepPlan] = Field(default_factory=list)


class InteractiveElement(BaseModel):
    """Compact, sanitized representation of a visible interactive page control."""

    handle: str
    tag: str = "a"
    role: str = ""
    text: str = ""
    href: str | None = None
    input_type: str | None = None
    placeholder: str | None = None
    aria_label: str | None = None
    section: Literal["header", "nav", "main", "sidebar", "footer", "unknown"] = "main"
    snippet: str = ""
    image_url: str | None = None


class PageSnapshot(BaseModel):
    """Minimized, sanitized DOM snapshot captured by the Chrome content script."""

    url: str
    domain: str
    title: str = ""
    meta_description: str = ""
    image_url: str | None = None
    page_hint: PageKind = "unknown"
    search_inputs: list[InteractiveElement] = Field(default_factory=list)
    navigation_links: list[InteractiveElement] = Field(default_factory=list)
    candidate_links: list[InteractiveElement] = Field(default_factory=list)
    pagination_controls: list[InteractiveElement] = Field(default_factory=list)
    main_text: str = ""
    structured_blocks: list[dict[str, str]] = Field(default_factory=list)
    table_rows: list[dict[str, str]] = Field(default_factory=list)
    has_infinite_scroll: bool = False
    detected_blocker: BlockerType = "none"


class FieldExtractionRule(BaseModel):
    """Reusable deterministic rule for extracting one schema column on a specific website."""

    column_key: str
    structured_block_keys: list[str] = Field(default_factory=list)
    text_labels: list[str] = Field(default_factory=list)
    regex_pattern: str | None = None
    from_title: bool = False
    multiline_section: bool = False


class SiteExtractionBlueprint(BaseModel):
    """Site-specific extraction blueprint learned once from sample pages and reused for 1,000s."""

    domain: str
    detail_url_substrings: list[str] = Field(default_factory=list)
    exclude_url_substrings: list[str] = Field(default_factory=list)
    relevance_keywords: list[str] = Field(default_factory=list)
    synonym_phrases: list[str] = Field(default_factory=list)
    exclude_keywords: list[str] = Field(default_factory=list)
    field_rules: list[FieldExtractionRule] = Field(default_factory=list)
    learned_from_urls: list[str] = Field(default_factory=list)


class NextAction(BaseModel):
    """Single safe browser instruction (or parallel batch of URLs) for the Chrome extension."""

    action_type: ActionType
    target_handle: str | None = None
    target_url: str | None = None
    batch_urls: list[str] = Field(default_factory=list)
    listing_urls: list[str] = Field(default_factory=list)
    query: str | None = None
    reason: str
    requires_confirmation: bool = False
    prefer_live_tab: bool = False


class PageVisitLog(BaseModel):
    """Audit record for each page queued, visited, skipped, or failed."""

    url: str
    canonical_url: str
    page_type: PageKind = "unknown"
    status: Literal["queued", "visited", "skipped", "failed", "blocked"] = "queued"
    relevance_reason: str | None = None
    error_message: str | None = None
    visited_at: datetime | None = None


class ExtractedRecord(BaseModel):
    """One cleaned, deduplicated record ready for review and Excel export."""

    id: str
    sheet_name: str = "Results"
    entity_key: str
    data: dict[str, Any] = Field(default_factory=dict)
    raw_data: dict[str, Any] = Field(default_factory=dict)
    source_urls: list[str] = Field(default_factory=list)
    image_url: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)
    extracted_at: datetime = Field(default_factory=_utcnow)


class TaskLimits(BaseModel):
    """Optional browsing pacing settings (no artificial page/time cutoff by default)."""

    max_pages: int | None = Field(default=None, ge=1)
    max_duration_seconds: int | None = Field(default=None, ge=15)
    polite_delay_ms: int = Field(default=0, ge=0, le=5000)


class TaskStats(BaseModel):
    """Live progress counters shown in the Chrome Side Panel."""

    pages_visited: int = 0
    relevant_found: int = 0
    records_extracted: int = 0
    pages_skipped: int = 0
    pages_failed: int = 0
    queued_pages: int = 0
    ai_calls_used: int = 0
    blueprint_hits: int = 0
    blueprint_active: bool = False
    limit_reached: bool = False
    more_results_may_exist: bool = False


class AIDisclosure(BaseModel):
    """Transparent disclosure of whether sanitized page data is sent to an external AI."""

    provider: Literal["mock", "gemini"]
    is_mock_mode: bool
    external_ai_used: bool
    message: str


class TaskSessionState(BaseModel):
    """Ephemeral active research task state (lives only in RAM; never saved to a DB)."""

    id: str
    objective: str
    domain: str
    start_url: str
    status: TaskStatus = "awaiting_approval"
    current_url: str = ""
    research_plan: ResearchPlan
    schema_def: DatasetSchema
    limits: TaskLimits = Field(default_factory=TaskLimits)
    stats: TaskStats = Field(default_factory=TaskStats)
    ai_disclosure: AIDisclosure
    pages: list[PageVisitLog] = Field(default_factory=list)
    records: list[ExtractedRecord] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    notice: str | None = None
    created_at: datetime = Field(default_factory=_utcnow)
    started_at: datetime | None = None
    completed_at: datetime | None = None


# --- API Request / Response DTOs ---


class PlanResearchRequest(BaseModel):
    objective: str = Field(..., min_length=5, max_length=2000)
    initial_page: PageSnapshot
    limits: TaskLimits | None = None
    supports_batch: bool = False
    batch_size: int = Field(default=12, ge=1, le=20)


class UpdateTaskConfigRequest(BaseModel):
    schema_def: DatasetSchema | None = None
    limits: TaskLimits | None = None


class StepResearchRequest(BaseModel):
    page: PageSnapshot | None = None
    requested_url: str | None = None
    page_error: str | None = None
    failed_url: str | None = None


class StepBatchRequest(BaseModel):
    """Submit a parallel batch of fetched pages in a single HTTP round-trip."""

    items: list[StepResearchRequest] = Field(default_factory=list)


class StepResearchResponse(BaseModel):
    task: TaskSessionState
    next_action: NextAction


class RecordUpdateRequest(BaseModel):
    data: dict[str, Any]

