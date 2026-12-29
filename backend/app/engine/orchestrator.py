"""Stateless ephemeral autonomous website research orchestrator with Hybrid Blueprint acceleration."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from uuid import uuid4

from app.config import Settings
from app.engine.blueprint import (
    _find_excluded_noun,
    _is_likely_detail_page,
    _normalize_keywords,
    evaluate_listing_with_blueprint,
    extract_record_with_blueprint,
    learn_detail_url_substrings,
    pick_backup_pagination_urls,
    pick_next_pagination_control,
    refine_blueprint_from_sample,
)
from app.engine.llm_client import (
    BorderlineCandidate,
    LLMClient,
    _column_match_tokens,
    _find_matching_kv,
    _keyword_match_score,
)
from app.engine.normalizer import (
    canonicalize_url,
    dedupe_url_key,
    extract_domain,
    merge_and_validate_record,
    same_domain,
)
from app.models.research import (
    AIDisclosure,
    DatasetSchema,
    ExtractedRecord,
    NextAction,
    PageSnapshot,
    PageVisitLog,
    SiteExtractionBlueprint,
    StepResearchRequest,
    TaskLimits,
    TaskSessionState,
)

# Cap per-task Gemini fallback calls for rare outlier pages so 1,000-row jobs stay quota-safe
_MAX_AI_OUTLIER_FALLBACKS = 5
# Cap multi-sample blueprint self-healing calls when Detail #1 was missing several columns
_MAX_AI_BLUEPRINT_HEALS = 2
# Cap batched semantic verification calls for ambiguous titles (~40 items/call = up to 320 borderline items)
_MAX_AI_BORDERLINE_BATCHES = 8
_BORDERLINE_FLUSH_SIZE = 30
# Cap semantic listing evaluations when titles don't literally repeat query words (e.g. 'ATV parts' -> Polaris/Yamaha)
_MAX_SEMANTIC_LISTING_EVALS = 60


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


_HIGH_PATH_PAGE_RE = re.compile(r"/(?:page/|page-|p/)(\d+)/?$", re.IGNORECASE)


def _reset_to_page_one_url(url: str) -> str | None:
    """If the user starts on Page 2+ of a search/listing (e.g. ?p=65, ?page_no=4,
    /page/5/, /page-3, or /p/4), return the Page 1 URL so Dataloom scans from the
    beginning instead of the empty tail end.
    """
    parsed = urlparse(url)
    has_high_page = False

    # 1. Check path-based pagination (/page/5/, /page-5, /p/5)
    new_path = parsed.path or "/"
    path_match = _HIGH_PATH_PAGE_RE.search(new_path)
    if path_match:
        try:
            if int(path_match.group(1)) > 1:
                has_high_page = True
                stripped = new_path[: path_match.start()]
                new_path = stripped or "/"
        except ValueError:
            pass

    # 2. Check query-based pagination (?p=5, ?page=5, ?page_no=5, etc.)
    params = parse_qsl(parsed.query, keep_blank_values=True)
    cleaned: list[tuple[str, str]] = []
    for k, v in params:
        if k.lower() in ("p", "page", "pg", "paged", "page_no", "pageno", "pagenum", "pagenumber"):
            try:
                if int(v.strip()) > 1:
                    has_high_page = True
                    continue
            except ValueError:
                pass
        cleaned.append((k, v))

    if not has_high_page:
        return None
    return urlunparse(
        (
            parsed.scheme,
            parsed.netloc,
            new_path,
            parsed.params,
            urlencode(cleaned),
            "",
        )
    )


def _looks_like_subcategory_listing(page: PageSnapshot) -> bool:
    """Detect when a URL queued as 'detail' actually opened a nested subcategory/listing page
    (e.g. /agriculture/hydraulic-hose/1-2-hydraulic-hose with 12 product cards and no specs),
    while never misclassifying real product detail pages that have spec tables + review pagers.
    """
    if page.page_hint == "detail":
        return False
    if len(page.structured_blocks) >= 2:
        return False
    main_links = [
        l
        for l in page.candidate_links
        if l.section == "main" and l.href and len(l.text.strip()) >= 5
    ]
    if len(main_links) < 6:
        return False
    current_key = dedupe_url_key(page.url)
    has_real_pager = any(
        (
            pg.href
            and "#" not in pg.href
            and dedupe_url_key(pg.href, base_url=page.url) != current_key
        )
        or (pg.href is None and bool(pg.handle))
        for pg in page.pagination_controls
    )
    return has_real_pager or len(main_links) >= 10


_CATEGORY_URL_RE = re.compile(
    r"/(?:category|categories|collection|collections|catalog|catalogue|department|departments|archive|tag)(?:/|$)",
    re.IGNORECASE,
)


def _is_category_like_url(url: str) -> bool:
    """Detect URLs that represent a category/collection listing rather than a single item."""
    path = urlparse(url).path or ""
    return bool(_CATEGORY_URL_RE.search(path))


def _detect_trusted_category_prefix(
    initial_page: PageSnapshot, plan_keywords: list[str]
) -> str | None:
    """Detect when the user starts directly inside a dedicated category page matching their topic."""
    if initial_page.page_hint != "listing":
        return None
    parsed = urlparse(initial_page.url)
    path_low = (parsed.path or "/").lower()
    query_low = (parsed.query or "").lower()
    if path_low in ("", "/", "/index.html"):
        return None
    if any(tok in path_low for tok in ("/search", "/catalogsearch")) or any(
        tok in query_low for tok in ("q=", "query=", "search=", "s=", "keyword=")
    ):
        return None

    keywords = _normalize_keywords(plan_keywords)
    if not keywords:
        return None
    min_m = max(1, min(len(keywords), 2 if len(keywords) >= 2 else 1))
    slug_and_title = f"{path_low.replace('-', ' ').replace('/', ' ')} {initial_page.title}"
    score, _ = _keyword_match_score(slug_and_title, keywords)
    if score >= min_m:
        base_path = parsed.path.rstrip("/")
        return dedupe_url_key(f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{base_path}")
    return None


@dataclass
class _TaskRuntime:
    """In-memory runtime state for one ephemeral research run (wiped after export)."""

    state: TaskSessionState
    initial_page: PageSnapshot
    llm: LLMClient
    supports_batch: bool = False
    batch_size: int = 12
    blueprint: SiteExtractionBlueprint | None = None
    trusted_category_prefix: str | None = None
    trusted_category_prefixes: list[str] = field(default_factory=list)
    listing_url_patterns: list[str] = field(default_factory=list)
    ai_fallback_calls: int = 0
    blueprint_heal_calls: int = 0
    columns_ever_filled: set[str] = field(default_factory=set)
    borderline_ai_calls: int = 0
    semantic_listing_evals: int = 0
    use_semantic_listing_eval: bool = False
    listing_calibrated: bool = False
    page1_relevant_titles: list[str] = field(default_factory=list)
    borderline_buffer: list[BorderlineCandidate] = field(default_factory=list)
    borderline_seen_canonicals: set[str] = field(default_factory=set)
    semantically_approved: set[str] = field(default_factory=set)
    url_queue: list[str] = field(default_factory=list)
    queued_page_types: dict[str, str] = field(default_factory=dict)
    listing_retries: dict[str, int] = field(default_factory=dict)
    force_live_tab_urls: set[str] = field(default_factory=set)
    visited_canonicals: set[str] = field(default_factory=set)
    queued_canonicals: set[str] = field(default_factory=set)
    listing_previews: dict[str, dict[str, Any]] = field(default_factory=dict)
    listing_images: dict[str, str] = field(default_factory=dict)
    search_submitted: bool = False
    scroll_attempts: int = 0
    consecutive_empty_scrolls: int = 0
    consecutive_empty_listings: int = 0
    awaiting_scroll_result: bool = False
    active_infinite_scroll: bool = False
    pending_paginate_handle: str | None = None
    paginate_clicks: int = 0
    last_touched: datetime = field(default_factory=_utcnow)


class ResearchOrchestrator:
    """Coordinates planning, hybrid blueprint learning, parallel batch navigation, and controls."""

    def __init__(
        self,
        *,
        settings: Settings,
        llm_client: LLMClient,
    ) -> None:
        self._settings = settings
        self._llm = llm_client
        self._sessions: dict[str, _TaskRuntime] = {}

    def _build_disclosure(
        self, llm: LLMClient, *, using_custom_key: bool = False
    ) -> AIDisclosure:
        if llm.is_mock:
            return AIDisclosure(
                provider="mock",
                is_mock_mode=True,
                external_ai_used=False,
                message=(
                    "DEV MOCK MODE: Running locally with generic heuristics. "
                    "No webpage content is sent to external AI APIs."
                ),
            )
        key_note = " using your own Gemini key" if using_custom_key else ""
        return AIDisclosure(
            provider="gemini",
            is_mock_mode=False,
            external_ai_used=True,
            message=(
                f"Hybrid Blueprint mode: Gemini ({self._settings.gemini_model}){key_note} "
                "analyzes sample pages once, then remaining pages extract locally. "
                "Nothing is stored after download."
            ),
        )

    def _purge_expired_sessions(self) -> None:
        """Automatically forget idle sessions from RAM after SESSION_TTL_MINUTES."""
        ttl = timedelta(minutes=max(1, self._settings.session_ttl_minutes))
        cutoff = _utcnow() - ttl
        expired_ids = [
            tid for tid, rt in self._sessions.items() if rt.last_touched < cutoff
        ]
        for tid in expired_ids:
            self._sessions.pop(tid, None)

    def _get_runtime(self, task_id: str) -> _TaskRuntime | None:
        rt = self._sessions.get(task_id)
        if rt is not None:
            rt.last_touched = _utcnow()
        return rt

    # --- 1. Planning & User Schema Customization ---

    def create_plan(
        self,
        *,
        objective: str,
        initial_page: PageSnapshot,
        limits: TaskLimits | None = None,
        llm_override: LLMClient | None = None,
        supports_batch: bool = False,
        batch_size: int = 12,
    ) -> TaskSessionState:
        self._purge_expired_sessions()
        active_llm = llm_override or self._llm
        plan_output = active_llm.plan_research(objective, initial_page)
        effective_limits = limits or TaskLimits()

        domain = initial_page.domain or extract_domain(initial_page.url)
        state = TaskSessionState(
            id=str(uuid4()),
            objective=objective.strip(),
            domain=domain,
            start_url=initial_page.url,
            current_url=initial_page.url,
            status="awaiting_approval",
            research_plan=plan_output.plan,
            schema_def=plan_output.schema_def,
            limits=effective_limits,
            ai_disclosure=self._build_disclosure(
                active_llm, using_custom_key=llm_override is not None
            ),
        )
        state.stats.ai_calls_used = 1  # Plan call
        trusted_prefix = _detect_trusted_category_prefix(
            initial_page, plan_output.plan.topic_keywords
        )
        self._sessions[state.id] = _TaskRuntime(
            state=state,
            initial_page=initial_page,
            llm=active_llm,
            supports_batch=supports_batch,
            batch_size=max(1, min(batch_size, 20)),
            trusted_category_prefix=trusted_prefix,
            trusted_category_prefixes=[trusted_prefix] if trusted_prefix else [],
        )
        return state

    def update_config(
        self,
        *,
        task_id: str,
        schema_def: DatasetSchema | None = None,
        limits: TaskLimits | None = None,
    ) -> TaskSessionState | None:
        rt = self._get_runtime(task_id)
        if rt is None:
            return None
        if schema_def is not None:
            rt.state.schema_def = schema_def
            # Invalidate any previously synthesized blueprint if user changed columns
            rt.blueprint = None
            rt.state.stats.blueprint_active = False
        if limits is not None:
            rt.state.limits = limits
        return rt.state

    # --- 2. Execution Controls (Start / Pause / Resume / Stop / Retry) ---

    def start_task(self, task_id: str) -> tuple[TaskSessionState, NextAction] | None:
        rt = self._get_runtime(task_id)
        if rt is None:
            return None

        rt.state.status = "running"
        rt.state.started_at = rt.state.started_at or _utcnow()
        rt.state.notice = None

        if (
            rt.state.research_plan.strategy == "site_search"
            and rt.initial_page.search_inputs
            and rt.state.research_plan.suggested_search_queries
            and not rt.search_submitted
        ):
            search_el = rt.initial_page.search_inputs[0]
            query = rt.state.research_plan.suggested_search_queries[0]
            rt.search_submitted = True
            return rt.state, NextAction(
                action_type="search",
                target_handle=search_el.handle,
                query=query,
                reason=f"Searching the website for '{query}'.",
            )

        # If the user launched Dataloom while their tab was still sitting on Page 2+ (e.g. ?p=65
        # from a previous crawl), automatically jump back to Page 1 so nothing is missed!
        page_one_url = _reset_to_page_one_url(rt.initial_page.url)
        if page_one_url and rt.initial_page.page_hint in ("listing", "search", "unknown"):
            rt.queued_page_types[dedupe_url_key(page_one_url)] = "listing"
            return rt.state, NextAction(
                action_type="navigate",
                target_url=page_one_url,
                listing_urls=[page_one_url],
                prefer_live_tab=True,
                reason="Jumping to Page 1 of results so no earlier pages are missed.",
            )

        return self.process_step(task_id=task_id, page=rt.initial_page)

    def pause_task(self, task_id: str) -> TaskSessionState | None:
        rt = self._get_runtime(task_id)
        if rt is None:
            return None
        if rt.state.status == "running":
            rt.state.status = "paused"
            rt.state.notice = "Research paused by user."
        return rt.state

    def resume_task(self, task_id: str) -> tuple[TaskSessionState, NextAction] | None:
        rt = self._get_runtime(task_id)
        if rt is None:
            return None
        rt.state.status = "running"
        rt.state.notice = None
        return rt.state, self._decide_next_action(rt)

    def stop_task(self, task_id: str) -> TaskSessionState | None:
        rt = self._get_runtime(task_id)
        if rt is None:
            return None
        rt.state.status = "stopped"
        rt.state.completed_at = _utcnow()
        rt.state.notice = (
            "Research stopped by user. Collected records remain ready for export."
        )
        return rt.state

    def retry_failed_pages(
        self, task_id: str
    ) -> tuple[TaskSessionState, NextAction] | None:
        rt = self._get_runtime(task_id)
        if rt is None:
            return None

        requeued = 0
        for log in rt.state.pages:
            if log.status == "failed":
                log.status = "queued"
                log.error_message = None
                log_key = dedupe_url_key(log.url)
                rt.visited_canonicals.discard(log_key)
                rt.queued_canonicals.discard(log_key)
                if log.url not in rt.url_queue:
                    rt.url_queue.append(log.url)
                    rt.queued_canonicals.add(log_key)
                requeued += 1

        rt.state.stats.pages_failed = sum(
            1 for p in rt.state.pages if p.status == "failed"
        )
        rt.state.stats.queued_pages = len(rt.url_queue)
        if requeued > 0:
            rt.state.status = "running"
            rt.state.completed_at = None
            rt.state.notice = f"Requeued {requeued} failed page(s) for retry."
        return rt.state, self._decide_next_action(rt)

    # --- 3. Core Multi-Page Research Step & Parallel Batch Ingestion ---

    def process_step(
        self,
        *,
        task_id: str,
        page: PageSnapshot | None = None,
        requested_url: str | None = None,
        page_error: str | None = None,
        failed_url: str | None = None,
    ) -> tuple[TaskSessionState, NextAction] | None:
        rt = self._get_runtime(task_id)
        if rt is None:
            return None

        immediate_action = self._ingest_single_item(
            rt,
            page=page,
            requested_url=requested_url,
            page_error=page_error,
            failed_url=failed_url,
        )
        if immediate_action is not None:
            return rt.state, immediate_action
        return rt.state, self._decide_next_action(rt)

    def process_batch(
        self,
        *,
        task_id: str,
        items: list[StepResearchRequest],
    ) -> tuple[TaskSessionState, NextAction] | None:
        """Ingest a parallel batch of fetched pages in one round-trip, then return the next batch."""
        rt = self._get_runtime(task_id)
        if rt is None:
            return None

        for item in items:
            immediate_action = self._ingest_single_item(
                rt,
                page=item.page,
                requested_url=item.requested_url,
                page_error=item.page_error,
                failed_url=item.failed_url,
            )
            if immediate_action is not None:
                # Pause/stop/blocker/budget cutoff halts batch ingestion immediately
                if immediate_action.action_type in ("pause_for_user", "finish"):
                    return rt.state, immediate_action

        return rt.state, self._decide_next_action(rt)

    def _ingest_single_item(
        self,
        rt: _TaskRuntime,
        *,
        page: PageSnapshot | None,
        requested_url: str | None = None,
        page_error: str | None,
        failed_url: str | None,
    ) -> NextAction | None:
        """Process one page snapshot or error. Returns a NextAction only if control must interrupt."""
        state = rt.state
        if state.status in ("paused", "stopped", "completed"):
            return NextAction(
                action_type="pause_for_user" if state.status == "paused" else "finish",
                reason=f"Task is currently {state.status}.",
            )

        req_key = dedupe_url_key(requested_url) if requested_url else None

        if page_error:
            err_url = failed_url or requested_url or state.current_url or state.start_url
            canonical = dedupe_url_key(err_url)
            rt.queued_canonicals.discard(canonical)
            if req_key:
                rt.queued_canonicals.discard(req_key)
            expected_err_kind = (
                rt.queued_page_types.get(canonical)
                or (rt.queued_page_types.get(req_key) if req_key else None)
                or "unknown"
            )

            # Auto-retry failed listing/pagination pages up to 2 times (forcing live-tab on retry)
            # so a single transient glitch on Page 11 NEVER snaps the pagination chain for Pages 12-66!
            if expected_err_kind == "listing" and rt.listing_retries.get(canonical, 0) < 2:
                rt.listing_retries[canonical] = rt.listing_retries.get(canonical, 0) + 1
                rt.force_live_tab_urls.add(canonical)
                rt.visited_canonicals.discard(canonical)
                if req_key:
                    rt.visited_canonicals.discard(req_key)
                if err_url not in rt.url_queue:
                    rt.url_queue.append(err_url)
                    rt.queued_canonicals.add(canonical)
                state.stats.queued_pages = len(rt.url_queue)
                return None

            self._record_page_log(
                rt,
                url=err_url,
                canonical=canonical,
                page_type=expected_err_kind,
                status="failed",
                error_message=page_error,
            )
            state.errors.append(f"{err_url}: {page_error}")
            state.stats.pages_failed = sum(
                1 for p in state.pages if p.status == "failed"
            )
            return None

        if page is None:
            return None

        state.current_url = page.url
        canonical = dedupe_url_key(page.url)

        # Propagate queued metadata across HTTP 301/302 redirects (e.g. /p/123 -> /p/123-slug
        # or http:// -> https://www.) so detail tags, Gemini approvals, previews & images never drop!
        if req_key and req_key != canonical:
            if req_key in rt.semantically_approved:
                rt.semantically_approved.add(canonical)
            if req_key in rt.listing_previews and canonical not in rt.listing_previews:
                rt.listing_previews[canonical] = rt.listing_previews[req_key]
            if req_key in rt.listing_images and canonical not in rt.listing_images:
                rt.listing_images[canonical] = rt.listing_images[req_key]

        # Responsible browsing guardrail: NEVER bypass CAPTCHAs, logins, paywalls, or rate limits
        if page.detected_blocker != "none":
            blocker_messages = {
                "captcha": "CAPTCHA verification detected. Dataloom will not bypass anti-bot gates.",
                "login_wall": "Login required on this page. Sign in manually or extract only public content.",
                "paywall": "Paywall or restricted access detected. Skipping restricted content.",
                "rate_limit": "Website rate limit detected. Pausing to respect site limits.",
            }
            msg = blocker_messages[page.detected_blocker]
            state.status = "paused"
            state.notice = msg
            state.errors.append(f"{page.url}: {msg}")
            self._record_page_log(
                rt,
                url=page.url,
                canonical=canonical,
                page_type=page.page_hint,
                status="blocked",
                error_message=msg,
            )
            return NextAction(action_type="pause_for_user", reason=msg)

        if self._is_budget_exhausted(rt):
            state.stats.limit_reached = True
            state.stats.more_results_may_exist = bool(rt.url_queue) or bool(
                page.pagination_controls
            )
            state.status = "completed"
            state.completed_at = _utcnow()
            state.notice = (
                f"Reached configured limit ({state.limits.max_pages} pages / "
                f"{state.limits.max_duration_seconds}s). "
                + (
                    "More matching results may exist beyond this limit."
                    if state.stats.more_results_may_exist
                    else "All discovered pages were processed."
                )
            )
            return NextAction(action_type="finish", reason=state.notice)

        rt.visited_canonicals.add(canonical)
        rt.queued_canonicals.discard(canonical)
        if req_key:
            rt.visited_canonicals.add(req_key)
            rt.queued_canonicals.discard(req_key)
        state.stats.pages_visited += 1

        expected_kind = rt.queued_page_types.get(canonical) or (
            rt.queued_page_types.get(req_key) if req_key else None
        )
        # Only treat URL as search/listing by pattern when it wasn't explicitly queued as a detail
        # product page (avoids misclassifying PHP/WordPress product URLs like product.php?p=12345!).
        is_explicit_search_path = any(
            tok in canonical.lower()
            for tok in ("/search", "/catalogsearch", "?q=", "&q=")
        )
        is_search_like = is_explicit_search_path or (
            expected_kind != "detail"
            and any(tok in canonical.lower() for tok in ("?page=", "&page=", "?p=", "&p="))
        )

        # If a URL queued as "detail" actually opened a nested subcategory/listing page
        # (e.g. /hydraulic-hose/1-2-hydraulic-hose with 12 product cards & no spec table),
        # automatically upgrade it to a listing page so we crawl all its products instead of
        # saving 1 fake record!
        is_subcat_listing = _looks_like_subcategory_listing(page)
        if expected_kind == "detail" and is_subcat_listing:
            expected_kind = "listing"
            rt.queued_page_types[canonical] = "listing"
            subcat_prefix = canonical.split("?")[0].rstrip("/")
            if subcat_prefix and subcat_prefix not in rt.trusted_category_prefixes:
                rt.trusted_category_prefixes.append(subcat_prefix)

        # FAST PATH 1: If we explicitly queued this URL as a detail item from a listing page
        # (and it's not a search/pagination/subcategory/multi-row table URL), extract it as a detail page!
        # This prevents e-commerce product pages with review pagers or related-item sliders
        # from being misclassified as listing pages.
        is_multi_row_table_page = expected_kind != "detail" and len(page.table_rows) >= 3
        if not is_subcat_listing and not is_multi_row_table_page and (
            (expected_kind == "detail" and not is_search_like)
            or (rt.blueprint is not None and expected_kind != "listing" and _is_likely_detail_page(page, rt.blueprint))
            or (
                expected_kind != "listing"
                and page.page_hint == "detail"
                and not page.pagination_controls
                and len(page.candidate_links) < 6
            )
        ):
            self._extract_detail_page(rt, page, canonical, pre_verified=(expected_kind == "detail"))
            return None

        # FAST PATH 2: If blueprint is active and keyword filtering proved reliable on Page 1
        # (use_semantic_listing_eval == False), evaluate locally with 0 LLM calls.
        # For broad/umbrella topics where item titles don't repeat the search word (e.g. 'ATV parts'
        # -> 'Radiator fits Polaris Sportsman', 'Books by Author' -> 'Mistborn'), automatically use
        # Gemini on listing pages while keeping 0-LLM-call local blueprint extraction on detail pages!
        evaluation = None
        used_blueprint_eval = False
        allow_blueprint_listing = (
            rt.blueprint is not None
            and (
                not rt.use_semantic_listing_eval
                or rt.semantic_listing_evals >= _MAX_SEMANTIC_LISTING_EVALS
            )
        )
        if allow_blueprint_listing:
            is_trusted_cat = any(
                canonical.startswith(pref) for pref in rt.trusted_category_prefixes if pref
            )
            evaluation = evaluate_listing_with_blueprint(
                rt.blueprint,
                state.research_plan,
                page,
                visited_canonicals=rt.visited_canonicals | rt.queued_canonicals,
                trusted_category=is_trusted_cat,
            )
            if evaluation is not None:
                used_blueprint_eval = True
                state.stats.blueprint_hits += 1

        if evaluation is None:
            evaluation = rt.llm.evaluate_page(state.objective, state.research_plan, page)
            state.stats.ai_calls_used += 1
            if rt.use_semantic_listing_eval:
                rt.semantic_listing_evals += 1

        if not evaluation.is_relevant:
            state.stats.pages_skipped += 1
            self._record_page_log(
                rt,
                url=page.url,
                canonical=canonical,
                page_type="irrelevant",
                status="skipped",
                relevance_reason=evaluation.reason,
            )
            # Never snap the pagination chain just because one intermediate search/listing
            # page happened to hold 12 accessories/tubes while matching items appear on later pages!
            if (
                (expected_kind == "listing" or page.page_hint == "listing")
                and page.pagination_controls
                and rt.consecutive_empty_listings < 12
            ):
                rt.consecutive_empty_listings += 1
                next_pg_url, next_pg_handle = pick_next_pagination_control(
                    page, rt.visited_canonicals | rt.queued_canonicals
                )
                if next_pg_url:
                    next_page_url = canonicalize_url(next_pg_url, base_url=page.url)
                    next_page_key = dedupe_url_key(next_page_url)
                    if (
                        same_domain(next_page_url, state.domain)
                        and next_page_key not in rt.visited_canonicals
                        and next_page_key not in rt.queued_canonicals
                    ):
                        rt.url_queue.append(next_page_url)
                        rt.queued_canonicals.add(next_page_key)
                        rt.queued_page_types[next_page_key] = "listing"
                        state.stats.queued_pages = len(rt.url_queue)
                elif next_pg_handle and rt.paginate_clicks < 500:
                    rt.pending_paginate_handle = next_pg_handle
            return None

        # Listing / Search / Home page -> queue relevant same-domain detail links & pagination
        if evaluation.page_kind in ("listing", "search", "home"):
            if not used_blueprint_eval and evaluation.relevant_urls:
                learned_prefixes = learn_detail_url_substrings(
                    [
                        canonicalize_url(u, base_url=page.url)
                        for u in evaluation.relevant_urls
                    ]
                )
                for pref in learned_prefixes:
                    if pref not in rt.listing_url_patterns:
                        rt.listing_url_patterns.append(pref)
                if rt.blueprint is not None:
                    for pref in learned_prefixes:
                        if pref not in rt.blueprint.detail_url_substrings:
                            rt.blueprint.detail_url_substrings.append(pref)

            self._record_page_log(
                rt,
                url=page.url,
                canonical=canonical,
                page_type=evaluation.page_kind,
                status="visited",
                relevance_reason=evaluation.reason,
            )

            for link in page.candidate_links:
                if link.href and link.image_url:
                    l_key = dedupe_url_key(link.href, base_url=page.url)
                    if l_key not in rt.listing_images:
                        rt.listing_images[l_key] = link.image_url

            for preview in evaluation.listing_previews:
                p_key = dedupe_url_key(preview.url, base_url=page.url)
                rt.listing_previews[p_key] = self._map_preview_fields(
                    preview.fields, state.schema_def
                )

            for skipped in evaluation.skipped_links:
                s_key = dedupe_url_key(skipped.url, base_url=page.url)
                if s_key not in rt.visited_canonicals:
                    state.stats.pages_skipped += 1
                    self._record_page_log(
                        rt,
                        url=skipped.url,
                        canonical=s_key,
                        page_type="irrelevant",
                        status="skipped",
                        relevance_reason=skipped.reason,
                    )

            # Queue explicit category/collection pages as LISTING pages (never detail!)
            # so Dataloom opens them in the live tab, runs AJAX if needed, and collects items inside.
            cat_urls_to_queue = list(evaluation.category_urls)
            detail_urls_to_queue: list[str] = []
            for raw_url in evaluation.relevant_urls:
                full_url = canonicalize_url(raw_url, base_url=page.url)
                if _is_category_like_url(full_url):
                    cat_urls_to_queue.append(full_url)
                else:
                    detail_urls_to_queue.append(full_url)

            newly_queued_on_page = 0
            for raw_cat in cat_urls_to_queue:
                cat_full = canonicalize_url(raw_cat, base_url=page.url)
                cat_key = dedupe_url_key(cat_full)
                if not same_domain(cat_full, state.domain):
                    continue
                cat_prefix = cat_key.split("?")[0].rstrip("/")
                if cat_prefix not in rt.trusted_category_prefixes:
                    rt.trusted_category_prefixes.append(cat_prefix)
                if (
                    cat_key not in rt.visited_canonicals
                    and cat_key not in rt.queued_canonicals
                ):
                    # Prioritize category pages ahead of stray homepage featured items
                    rt.url_queue.insert(0, cat_full)
                    rt.queued_canonicals.add(cat_key)
                    rt.queued_page_types[cat_key] = "listing"
                    newly_queued_on_page += 1
                    self._record_page_log(
                        rt,
                        url=cat_full,
                        canonical=cat_key,
                        page_type="listing",
                        status="queued",
                        relevance_reason="Matched category/collection page to explore.",
                    )

            is_on_trusted_cat = any(
                canonical.startswith(pref) for pref in rt.trusted_category_prefixes if pref
            )
            # Record LLM-approved titles from the first REAL listing/search/category page
            # (never locking calibration onto a single featured product from a homepage!)
            if (
                not used_blueprint_eval
                and not rt.listing_calibrated
                and detail_urls_to_queue
                and (evaluation.page_kind != "home" or len(detail_urls_to_queue) >= 3)
            ):
                title_by_url = {
                    dedupe_url_key(l.href, base_url=page.url): f"{l.text} {l.href}"
                    for l in page.candidate_links
                    if l.href
                }
                rt.page1_relevant_titles = [
                    title_by_url[dedupe_url_key(u)]
                    for u in detail_urls_to_queue
                    if dedupe_url_key(u) in title_by_url
                ]
                if rt.blueprint is not None and rt.page1_relevant_titles:
                    self._calibrate_listing_strategy(rt)

            for full_url in detail_urls_to_queue:
                if not same_domain(full_url, state.domain):
                    continue
                full_key = dedupe_url_key(full_url)
                if (
                    full_key not in rt.visited_canonicals
                    and full_key not in rt.queued_canonicals
                ):
                    rt.url_queue.append(full_url)
                    rt.queued_canonicals.add(full_key)
                    rt.queued_page_types[full_key] = "detail"
                    newly_queued_on_page += 1
                    # Every URL explicitly approved by Gemini on a listing page (or on a trusted
                    # category page) is already semantically verified — never reject it on its
                    # detail page solely for missing a literal search keyword!
                    if not used_blueprint_eval or is_on_trusted_cat:
                        rt.semantically_approved.add(full_key)
                    state.stats.relevant_found += 1
                    self._record_page_log(
                        rt,
                        url=full_url,
                        canonical=full_key,
                        page_type="detail",
                        status="queued",
                    )

            # Single-page / multi-page HTML data table with no separate detail links:
            # extract every matching table row directly into records (0 extra AI calls!)
            if (
                not detail_urls_to_queue
                and not cat_urls_to_queue
                and len(page.table_rows) >= 2
            ):
                table_extracted = self._extract_inline_table_records(rt, page)
                newly_queued_on_page += table_extracted

            # Queue ambiguous/synonym borderline candidates for batched strict AI verification
            for cand in evaluation.borderline_links:
                b_full = canonicalize_url(cand.url, base_url=page.url)
                b_key = dedupe_url_key(b_full)
                if not same_domain(b_full, state.domain):
                    continue
                if (
                    b_key not in rt.visited_canonicals
                    and b_key not in rt.queued_canonicals
                    and b_key not in rt.borderline_seen_canonicals
                ):
                    rt.borderline_seen_canonicals.add(b_key)
                    newly_queued_on_page += 1
                    rt.borderline_buffer.append(
                        BorderlineCandidate(
                            url=b_full,
                            title=cand.title,
                            snippet=cand.snippet,
                            source_category=cand.source_category,
                        )
                    )
            if len(rt.borderline_buffer) >= _BORDERLINE_FLUSH_SIZE:
                self._flush_borderline_buffer(rt)

            # Safety net: if an LLM evaluation found relevant items on a listing page
            # (e.g. Page 1) but omitted pagination or echoed the current URL, fall back
            # to deterministic pagination discovery so we never stop after Page 1!
            next_pg_url = evaluation.pagination_url
            next_pg_handle = evaluation.pagination_handle
            if next_pg_url:
                cand_pg_key = dedupe_url_key(next_pg_url, base_url=page.url)
                if cand_pg_key == canonical or cand_pg_key in rt.visited_canonicals:
                    next_pg_url = None
            if not next_pg_url and not next_pg_handle and page.pagination_controls:
                next_pg_url, next_pg_handle = pick_next_pagination_control(
                    page, rt.visited_canonicals | rt.queued_canonicals
                )

            if next_pg_url:
                next_page_url = canonicalize_url(next_pg_url, base_url=page.url)
                next_page_key = dedupe_url_key(next_page_url)
                if (
                    same_domain(next_page_url, state.domain)
                    and next_page_key not in rt.visited_canonicals
                    and next_page_key not in rt.queued_canonicals
                ):
                    rt.url_queue.append(next_page_url)
                    rt.queued_canonicals.add(next_page_key)
                    rt.queued_page_types[next_page_key] = "listing"
                    self._record_page_log(
                        rt,
                        url=next_page_url,
                        canonical=next_page_key,
                        page_type="listing",
                        status="queued",
                        relevance_reason="Next pagination result page.",
                    )
                # Queue up to 2 upcoming numbered backup page links (e.g. Page 3, Page 4) so
                # even a permanent error on one intermediate page cannot snap the whole chain!
                for backup_raw in pick_backup_pagination_urls(
                    page,
                    rt.visited_canonicals | rt.queued_canonicals,
                    primary_url=next_pg_url,
                    max_extra=2,
                ):
                    backup_url = canonicalize_url(backup_raw, base_url=page.url)
                    backup_key = dedupe_url_key(backup_url)
                    if (
                        same_domain(backup_url, state.domain)
                        and backup_key not in rt.visited_canonicals
                        and backup_key not in rt.queued_canonicals
                    ):
                        rt.url_queue.append(backup_url)
                        rt.queued_canonicals.add(backup_key)
                        rt.queued_page_types[backup_key] = "listing"
                        self._record_page_log(
                            rt,
                            url=backup_url,
                            canonical=backup_key,
                            page_type="listing",
                            status="queued",
                            relevance_reason="Backup numbered pagination anchor.",
                        )
            elif next_pg_handle and rt.paginate_clicks < 500:
                rt.pending_paginate_handle = next_pg_handle

            if rt.pending_paginate_handle and not rt.url_queue:
                handle_to_click = rt.pending_paginate_handle
                rt.pending_paginate_handle = None
                rt.paginate_clicks += 1
                state.stats.queued_pages = 0
                return NextAction(
                    action_type="paginate",
                    target_handle=handle_to_click,
                    reason="Clicking Load More / Next button to reveal additional listings.",
                )

            if newly_queued_on_page > 0:
                rt.consecutive_empty_listings = 0
            else:
                rt.consecutive_empty_listings += 1

            if rt.awaiting_scroll_result:
                rt.awaiting_scroll_result = False
                if newly_queued_on_page == 0:
                    rt.consecutive_empty_scrolls += 1
                else:
                    rt.consecutive_empty_scrolls = 0

            rt.active_infinite_scroll = bool(
                page.has_infinite_scroll
                and not next_pg_url
                and not next_pg_handle
                and not page.pagination_controls
                and rt.scroll_attempts < 40
                and rt.consecutive_empty_scrolls < 2
            )

            if rt.active_infinite_scroll and not rt.url_queue:
                rt.scroll_attempts += 1
                rt.awaiting_scroll_result = True
                state.stats.queued_pages = len(rt.url_queue)
                return NextAction(
                    action_type="scroll",
                    reason="Scrolling to load additional items from infinite-scroll listing.",
                )

            state.stats.queued_pages = len(rt.url_queue)
            return None

        # Multi-row HTML data table page classified as 'detail' by LLM/heuristics:
        # extract every table row directly rather than collapsing the whole table into 1 record!
        if expected_kind != "detail" and len(page.table_rows) >= 3:
            table_extracted = self._extract_inline_table_records(rt, page)
            if table_extracted >= 2:
                self._record_page_log(
                    rt,
                    url=page.url,
                    canonical=canonical,
                    page_type="listing",
                    status="visited",
                    relevance_reason=f"Extracted {table_extracted} record(s) directly from HTML data table.",
                )
                state.stats.queued_pages = len(rt.url_queue)
                return None

        # Detail page -> extract via blueprint (or learn blueprint on first sample detail page)
        self._extract_detail_page(rt, page, canonical)
        return None

    def _extract_inline_table_records(
        self, rt: _TaskRuntime, page: PageSnapshot
    ) -> int:
        """Extract multiple records directly from an HTML data table on a single page."""
        state = rt.state
        if not page.table_rows or not state.schema_def.columns:
            return 0

        keywords = _normalize_keywords(
            (rt.blueprint.relevance_keywords if rt.blueprint else None)
            or state.research_plan.topic_keywords
        )
        exclude_kws = rt.blueprint.exclude_keywords if rt.blueprint else []
        min_m = max(1, min(len(keywords), 2 if len(keywords) >= 2 else 1)) if keywords else 0
        page_ctx = f"{page.title} {page.url.replace('-', ' ').replace('/', ' ')}"
        page_matches_topic = bool(
            keywords and _keyword_match_score(page_ctx, keywords)[0] >= min_m
        )

        first_text_col = next(
            (
                c
                for c in state.schema_def.columns
                if c.type == "text"
                and c.key != "source_url"
                and not any(tok in c.key.lower() for tok in ("image", "photo", "thumbnail", "picture"))
            ),
            None,
        )

        extracted_count = 0
        for raw_row in page.table_rows:
            row_kv = {
                k.strip().lower(): v.strip()
                for k, v in raw_row.items()
                if not k.startswith("__") and k.strip() and v.strip()
            }
            if not row_kv:
                continue

            row_haystack = " ".join(row_kv.values())
            if exclude_kws and _find_excluded_noun(row_haystack, exclude_kws, keywords):
                continue
            if keywords and not page_matches_topic:
                row_score, _ = _keyword_match_score(row_haystack, keywords)
                if row_score < 1:
                    continue

            row_url = raw_row.get("__row_url__") or page.url
            row_img = raw_row.get("__row_image__")
            mapped: dict[str, Any] = {}
            filled_non_url = 0

            for col in state.schema_def.columns:
                col_low = col.key.lower()
                if any(tok in col_low for tok in ("image", "photo", "thumbnail", "picture")):
                    mapped[col.key] = row_img
                    continue
                if col.key == "source_url" or col.type == "url":
                    mapped[col.key] = row_url
                    continue
                val = _find_matching_kv(_column_match_tokens(col), row_kv)
                mapped[col.key] = val
                if val is not None:
                    filled_non_url += 1

            # Fallback for primary name column if the table header was generic (e.g. "Item" / "Description")
            if (
                first_text_col is not None
                and mapped.get(first_text_col.key) is None
                and (filled_non_url >= 1 or len(row_kv) >= 2)
            ):
                first_val = next(iter(row_kv.values()), None)
                if first_val:
                    mapped[first_text_col.key] = first_val
                    filled_non_url += 1

            if filled_non_url < 1:
                continue

            self._upsert_merged_record(
                rt,
                mapped,
                source_url=row_url,
                image_url=row_img,
                dedupe_by_url=False,
            )
            extracted_count += 1

        if extracted_count > 0:
            state.stats.relevant_found += extracted_count
            state.stats.records_extracted = len(state.records)
        return extracted_count

    def _extract_detail_page(
        self,
        rt: _TaskRuntime,
        page: PageSnapshot,
        canonical: str,
        *,
        pre_verified: bool = False,
    ) -> None:
        state = rt.state
        extraction = None

        if rt.blueprint is not None:
            bp_result, coverage = extract_record_with_blueprint(
                rt.blueprint,
                state.schema_def,
                page,
                pre_verified=pre_verified,
                semantically_approved=(canonical in rt.semantically_approved),
            )
            # Count how many non-URL fields were populated; if a rich page with >=3 columns
            # only filled <=1 field (e.g. just the page title), fall back to LLM cleanly.
            non_url_cols = [
                c
                for c in state.schema_def.columns
                if c.key != "source_url"
                and c.type != "url"
                and not any(tok in c.key.lower() for tok in ("image", "photo", "thumbnail", "picture"))
            ]
            filled_non_url = sum(
                1 for c in non_url_cols if bp_result.fields.get(c.key) is not None
            )
            unlearned_cols = [
                c.key for c in non_url_cols if c.key not in rt.columns_ever_filled
            ]
            # Multi-sample blueprint healing: if Detail #1 was missing >= 2 columns and a later
            # early detail page has rich content, ask LLM once to extract & teach the missing rules!
            needs_blueprint_heal = (
                bp_result.is_relevant
                and len(unlearned_cols) >= 2
                and len(state.records) <= 4
                and len(page.main_text) >= 250
                and rt.blueprint_heal_calls < _MAX_AI_BLUEPRINT_HEALS
            )
            is_low_coverage = (
                coverage == 0.0
                or (len(non_url_cols) >= 3 and filled_non_url <= 1)
            )
            is_outlier = (
                bp_result.is_relevant
                and is_low_coverage
                and len(page.main_text) >= 250
                and rt.ai_fallback_calls < _MAX_AI_OUTLIER_FALLBACKS
            )
            if not is_outlier and not needs_blueprint_heal:
                extraction = bp_result
                state.stats.blueprint_hits += 1
            elif needs_blueprint_heal:
                rt.blueprint_heal_calls += 1
            else:
                rt.ai_fallback_calls += 1

        if extraction is None:
            extraction = rt.llm.extract_record(state.objective, state.schema_def, page)
            state.stats.ai_calls_used += 1

            # Synthesize on Detail #1, OR incrementally heal missing column rules on early pages!
            if extraction.is_relevant and rt.blueprint is None:
                bp = rt.llm.synthesize_blueprint(
                    state.objective,
                    state.research_plan,
                    state.schema_def,
                    page,
                    extraction.fields,
                )
                state.stats.ai_calls_used += 1
                bp = refine_blueprint_from_sample(
                    bp, state.schema_def, page, extraction.fields
                )
                for pref in rt.listing_url_patterns:
                    if pref not in bp.detail_url_substrings:
                        bp.detail_url_substrings.append(pref)
                for pref in learn_detail_url_substrings([canonical]):
                    if pref not in bp.detail_url_substrings:
                        bp.detail_url_substrings.append(pref)
                rt.blueprint = bp
                state.stats.blueprint_active = True
                if rt.page1_relevant_titles and not rt.listing_calibrated:
                    self._calibrate_listing_strategy(rt)
            elif extraction.is_relevant and rt.blueprint is not None:
                # Patch any newly discovered column rules into the active blueprint!
                rt.blueprint = refine_blueprint_from_sample(
                    rt.blueprint, state.schema_def, page, extraction.fields
                )

        if not extraction.is_relevant:
            state.stats.pages_skipped += 1
            self._record_page_log(
                rt,
                url=page.url,
                canonical=canonical,
                page_type="irrelevant",
                status="skipped",
                relevance_reason=extraction.reason,
            )
            return

        for k, v in extraction.fields.items():
            if v is not None and str(v).strip():
                rt.columns_ever_filled.add(k)

        combined_fields = dict(rt.listing_previews.get(canonical, {}))
        for k, v in extraction.fields.items():
            if v is not None:
                combined_fields[k] = v

        resolved_image = page.image_url or rt.listing_images.get(canonical)
        if resolved_image:
            for col in state.schema_def.columns:
                if (
                    any(tok in col.key.lower() for tok in ("image", "photo", "thumbnail", "picture"))
                    and not combined_fields.get(col.key)
                ):
                    combined_fields[col.key] = resolved_image

        self._upsert_merged_record(
            rt,
            combined_fields,
            source_url=page.url,
            image_url=resolved_image,
        )
        self._record_page_log(
            rt,
            url=page.url,
            canonical=canonical,
            page_type="detail",
            status="visited",
            relevance_reason=extraction.reason,
        )
        state.stats.records_extracted = len(state.records)
        state.stats.queued_pages = len(rt.url_queue)

    # --- 4. Record Inspection, User Editing & Zero-Storage Wipe ---

    def get_task(self, task_id: str) -> TaskSessionState | None:
        rt = self._get_runtime(task_id)
        return rt.state if rt is not None else None

    def update_record(
        self,
        *,
        task_id: str,
        record_id: str,
        patch_data: dict[str, Any],
    ) -> ExtractedRecord | None:
        rt = self._get_runtime(task_id)
        if rt is None:
            return None
        for idx, rec in enumerate(rt.state.records):
            if rec.id == record_id:
                merged = merge_and_validate_record(
                    existing=rec,
                    new_raw_fields=patch_data,
                    source_url=rec.source_urls[0]
                    if rec.source_urls
                    else rt.state.start_url,
                    schema=rt.state.schema_def,
                    sheet_name=rec.sheet_name,
                )
                rt.state.records[idx] = merged
                return merged
        return None

    def delete_record(self, *, task_id: str, record_id: str) -> bool:
        rt = self._get_runtime(task_id)
        if rt is None:
            return False
        before = len(rt.state.records)
        rt.state.records = [r for r in rt.state.records if r.id != record_id]
        if len(rt.state.records) < before:
            rt.state.stats.records_extracted = len(rt.state.records)
            return True
        return False

    def clear_task_session(self, task_id: str) -> bool:
        """Immediately forget all prompts, URLs, and extracted records for this session."""
        rt = self._sessions.pop(task_id, None)
        if rt is None:
            return False
        rt.state.records.clear()
        rt.state.pages.clear()
        rt.url_queue.clear()
        rt.listing_previews.clear()
        rt.listing_images.clear()
        rt.borderline_buffer.clear()
        rt.borderline_seen_canonicals.clear()
        rt.semantically_approved.clear()
        return True

    def _calibrate_listing_strategy(self, rt: _TaskRuntime) -> None:
        """Self-calibrate whether keyword matching captures this site's titles or if semantic
        listing evaluation is needed (e.g. 'ATV parts' -> 'Radiator fits Polaris Sportsman').
        """
        rt.listing_calibrated = True
        if not rt.page1_relevant_titles or rt.blueprint is None:
            return
        kws = _normalize_keywords(
            rt.blueprint.relevance_keywords or rt.state.research_plan.topic_keywords
        )
        if not kws:
            return
        min_m = max(1, min(len(kws), 2 if len(kws) >= 2 else 1))
        hits = sum(
            1
            for txt in rt.page1_relevant_titles
            if _keyword_match_score(txt, kws)[0] >= min_m
        )
        if (hits / len(rt.page1_relevant_titles)) < 0.75:
            rt.use_semantic_listing_eval = True

    def _flush_borderline_buffer(self, rt: _TaskRuntime) -> int:
        """Verify buffered ambiguous links in one compact AI batch (strict precision)."""
        if not rt.borderline_buffer:
            return 0
        state = rt.state
        batch = rt.borderline_buffer[:40]
        del rt.borderline_buffer[:40]

        approved_urls: list[str] = []
        has_semantic_verifier = (
            type(rt.llm).classify_borderline_links is not LLMClient.classify_borderline_links
        )
        if has_semantic_verifier and rt.borderline_ai_calls < _MAX_AI_BORDERLINE_BATCHES:
            rt.borderline_ai_calls += 1
            try:
                approved_urls = rt.llm.classify_borderline_links(
                    state.objective,
                    state.research_plan,
                    batch,
                )
                state.stats.ai_calls_used += 1
            except Exception:
                approved_urls = []
        elif has_semantic_verifier and rt.borderline_ai_calls >= _MAX_AI_BORDERLINE_BATCHES:
            if not state.notice:
                state.notice = (
                    "Reached borderline AI verification cap to protect free-tier quota; "
                    "clear matches were still collected automatically."
                )

        approved_set = {dedupe_url_key(u) for u in approved_urls}
        queued_now = 0
        for cand in batch:
            c_url = canonicalize_url(cand.url)
            c_key = dedupe_url_key(c_url)
            if c_key in approved_set:
                if (
                    same_domain(c_url, state.domain)
                    and c_key not in rt.visited_canonicals
                    and c_key not in rt.queued_canonicals
                ):
                    rt.url_queue.append(c_url)
                    rt.queued_canonicals.add(c_key)
                    rt.queued_page_types[c_key] = "detail"
                    rt.semantically_approved.add(c_key)
                    state.stats.relevant_found += 1
                    queued_now += 1
                    self._record_page_log(
                        rt,
                        url=c_url,
                        canonical=c_key,
                        page_type="detail",
                        status="queued",
                        relevance_reason="Approved by semantic borderline verifier.",
                    )
            else:
                if c_key not in rt.visited_canonicals:
                    state.stats.pages_skipped += 1
                    self._record_page_log(
                        rt,
                        url=c_url,
                        canonical=c_key,
                        page_type="irrelevant",
                        status="skipped",
                        relevance_reason=(
                            f"Semantic verifier rejected borderline item '{cand.title or c_url}'."
                        ),
                    )
        return queued_now

    # --- Internal Helpers ---

    def _is_budget_exhausted(self, rt: _TaskRuntime) -> bool:
        state = rt.state
        if (
            state.limits.max_pages is not None
            and state.stats.pages_visited >= state.limits.max_pages
        ):
            return True
        if (
            state.limits.max_duration_seconds is not None
            and state.started_at is not None
        ):
            elapsed = (_utcnow() - state.started_at).total_seconds()
            if elapsed >= state.limits.max_duration_seconds:
                return True
        return False

    def _decide_next_action(self, rt: _TaskRuntime) -> NextAction:
        state = rt.state
        if self._is_budget_exhausted(rt):
            state.stats.limit_reached = True
            state.stats.more_results_may_exist = bool(rt.url_queue)
            state.status = "completed"
            state.completed_at = _utcnow()
            state.notice = (
                f"Reached page/time limit ({state.limits.max_pages} pages). "
                + (
                    f"{len(rt.url_queue)} queued page(s) remain beyond the limit."
                    if rt.url_queue
                    else ""
                )
            ).strip()
            return NextAction(action_type="finish", reason=state.notice)

        # Drain already-visited URLs from the front of the queue.
        # Once the site blueprint is active, allow up to 1 listing/pagination URL to ride
        # in the SAME parallel batch as detail URLs (tagged in `listing_urls`) so SSR sites
        # fetch Page N+1 in ~150ms alongside Page N's products, while JS SPAs automatically
        # fall back to loading that listing URL in the live Chrome tab!
        pending_batch: list[str] = []
        batch_listing_urls: list[str] = []
        max_pop = rt.batch_size if (rt.supports_batch and rt.blueprint is not None) else 1
        if state.limits.max_pages is not None:
            remaining_budget = max(0, state.limits.max_pages - state.stats.pages_visited)
            max_pop = min(max_pop, remaining_budget)

        while rt.url_queue and len(pending_batch) < max_pop:
            peek_url = rt.url_queue[0]
            peek_key = dedupe_url_key(peek_url)
            if peek_key in rt.visited_canonicals:
                rt.url_queue.pop(0)
                continue
            is_listing_url = rt.queued_page_types.get(peek_key) == "listing"
            if is_listing_url:
                must_live_tab = (
                    peek_key in rt.force_live_tab_urls
                    or _is_category_like_url(peek_url)
                    or any(
                        peek_key.startswith(pref)
                        for pref in rt.trusted_category_prefixes
                        if pref
                    )
                )
                if max_pop == 1 or (must_live_tab and not pending_batch):
                    rt.url_queue.pop(0)
                    state.stats.queued_pages = len(rt.url_queue)
                    return NextAction(
                        action_type="navigate",
                        target_url=peek_url,
                        listing_urls=[peek_url],
                        prefer_live_tab=must_live_tab,
                        reason=(
                            f"Loading category/results page "
                            f"({len(rt.url_queue)} queued)."
                        ),
                    )
                if must_live_tab and pending_batch:
                    break
                if batch_listing_urls:
                    # Keep at most 1 listing page per batch so pagination stays ordered
                    break
                rt.url_queue.pop(0)
                pending_batch.append(peek_url)
                batch_listing_urls.append(peek_url)
                continue
            rt.url_queue.pop(0)
            pending_batch.append(peek_url)

        if len(pending_batch) > 1:
            state.stats.queued_pages = len(rt.url_queue)
            return NextAction(
                action_type="batch_navigate",
                batch_urls=pending_batch,
                listing_urls=batch_listing_urls,
                reason=(
                    f"Fetching {len(pending_batch)} pages in parallel via learned blueprint "
                    f"({len(rt.url_queue)} remaining in queue)."
                ),
            )

        if len(pending_batch) == 1:
            state.stats.queued_pages = len(rt.url_queue)
            return NextAction(
                action_type="navigate",
                target_url=pending_batch[0],
                listing_urls=batch_listing_urls,
                reason=f"Visiting queued page ({len(rt.url_queue)} remaining in queue).",
            )

        if rt.pending_paginate_handle and rt.paginate_clicks < 500:
            handle_to_click = rt.pending_paginate_handle
            rt.pending_paginate_handle = None
            rt.paginate_clicks += 1
            return NextAction(
                action_type="paginate",
                target_handle=handle_to_click,
                reason="Clicking Load More / Next button to fetch additional results.",
            )

        if (
            rt.active_infinite_scroll
            and rt.scroll_attempts < 40
            and rt.consecutive_empty_scrolls < 2
        ):
            rt.scroll_attempts += 1
            rt.awaiting_scroll_result = True
            return NextAction(
                action_type="scroll",
                reason="Scrolling infinite-scroll listing to reveal additional items.",
            )

        # Before finishing, flush any remaining buffered borderline titles through the
        # strict semantic verifier so genuine renamed/synonym items are never missed!
        if rt.borderline_buffer:
            newly_approved = self._flush_borderline_buffer(rt)
            if newly_approved > 0 or rt.url_queue:
                return self._decide_next_action(rt)

        state.status = "completed"
        state.completed_at = _utcnow()
        state.stats.queued_pages = 0
        if state.stats.records_extracted == 0 and not state.notice:
            state.notice = (
                f"Visited {state.stats.pages_visited} page(s) and found 0 matching records. "
                "Make sure you start on Page 1 of search results, a category page, or the site homepage."
            )
        return NextAction(
            action_type="finish",
            reason=(
                f"Research complete: visited {state.stats.pages_visited} page(s) "
                f"and collected {state.stats.records_extracted} unique record(s)."
            ),
        )

    def _map_preview_fields(
        self, raw_preview: dict[str, Any], schema: DatasetSchema
    ) -> dict[str, Any]:
        """Map generic preview tokens (__title__, __price__) onto the dynamic schema columns."""
        mapped: dict[str, Any] = {}
        for k, v in raw_preview.items():
            if k == "__title__" and schema.columns:
                mapped[schema.columns[0].key] = v
            elif k == "__price__":
                price_col = next(
                    (c for c in schema.columns if c.type == "currency"), None
                )
                if price_col is not None:
                    mapped[price_col.key] = v
            else:
                mapped[k] = v
        return mapped

    def _upsert_merged_record(
        self,
        rt: _TaskRuntime,
        raw_fields: dict[str, Any],
        *,
        source_url: str,
        image_url: str | None = None,
        dedupe_by_url: bool = True,
    ) -> None:
        candidate = merge_and_validate_record(
            existing=None,
            new_raw_fields=raw_fields,
            source_url=source_url,
            schema=rt.state.schema_def,
            image_url=image_url,
        )
        canonical_src = dedupe_url_key(source_url)

        for idx, existing in enumerate(rt.state.records):
            existing_canonicals = {dedupe_url_key(u) for u in existing.source_urls}
            if existing.entity_key == candidate.entity_key or (
                dedupe_by_url and canonical_src in existing_canonicals
            ):
                rt.state.records[idx] = merge_and_validate_record(
                    existing=existing,
                    new_raw_fields=raw_fields,
                    source_url=source_url,
                    schema=rt.state.schema_def,
                    image_url=image_url,
                )
                return

        rt.state.records.append(candidate)

    def _record_page_log(
        self,
        rt: _TaskRuntime,
        *,
        url: str,
        canonical: str,
        page_type: str,
        status: str,
        relevance_reason: str | None = None,
        error_message: str | None = None,
    ) -> None:
        for log in rt.state.pages:
            if log.canonical_url == canonical:
                log.page_type = page_type  # type: ignore[assignment]
                log.status = status  # type: ignore[assignment]
                if relevance_reason is not None:
                    log.relevance_reason = relevance_reason
                log.error_message = error_message
                if status in ("visited", "skipped", "failed", "blocked"):
                    log.visited_at = _utcnow()
                return

        rt.state.pages.append(
            PageVisitLog(
                url=url,
                canonical_url=canonical,
                page_type=page_type,  # type: ignore[assignment]
                status=status,  # type: ignore[assignment]
                relevance_reason=relevance_reason,
                error_message=error_message,
                visited_at=_utcnow() if status != "queued" else None,
            )
        )
