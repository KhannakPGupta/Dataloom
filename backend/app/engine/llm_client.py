"""Modular AI layer: Google Gemini structured outputs + domain-agnostic Mock Mode."""

from abc import ABC, abstractmethod
import json
import re
import time
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field

from app.config import Settings
from app.models.research import (
    ColumnSchema,
    ColumnType,
    DatasetSchema,
    FieldExtractionRule,
    PageKind,
    PageSnapshot,
    ResearchPlan,
    ResearchStepPlan,
    SiteExtractionBlueprint,
)


# --- Internal Structured Output Models ---


class PlanAndSchemaOutput(BaseModel):
    plan: ResearchPlan
    schema_def: DatasetSchema


class SkippedLink(BaseModel):
    url: str
    reason: str


class ListingPreview(BaseModel):
    url: str
    fields: dict[str, Any] = Field(default_factory=dict)


class BorderlineCandidate(BaseModel):
    """Ambiguous listing link queued for batched semantic verification."""

    url: str
    title: str = ""
    snippet: str = ""
    source_category: str | None = None


class PageEvaluation(BaseModel):
    page_kind: PageKind
    is_relevant: bool
    reason: str
    relevant_urls: list[str] = Field(default_factory=list)
    category_urls: list[str] = Field(default_factory=list)
    skipped_links: list[SkippedLink] = Field(default_factory=list)
    borderline_links: list[BorderlineCandidate] = Field(default_factory=list)
    listing_previews: list[ListingPreview] = Field(default_factory=list)
    pagination_url: str | None = None
    pagination_handle: str | None = None


class ExtractionResult(BaseModel):
    is_relevant: bool
    reason: str
    fields: dict[str, Any] = Field(default_factory=dict)


class LLMClient(ABC):
    """Provider-agnostic interface for Dataloom's AI reasoning stages."""

    @property
    @abstractmethod
    def provider_name(self) -> Literal["mock", "gemini"]:
        raise NotImplementedError

    @property
    def is_mock(self) -> bool:
        return self.provider_name == "mock"

    @abstractmethod
    def plan_research(
        self, objective: str, snapshot: PageSnapshot
    ) -> PlanAndSchemaOutput:
        raise NotImplementedError

    @abstractmethod
    def evaluate_page(
        self, objective: str, plan: ResearchPlan, snapshot: PageSnapshot
    ) -> PageEvaluation:
        raise NotImplementedError

    @abstractmethod
    def extract_record(
        self, objective: str, schema: DatasetSchema, snapshot: PageSnapshot
    ) -> ExtractionResult:
        raise NotImplementedError

    @abstractmethod
    def synthesize_blueprint(
        self,
        objective: str,
        plan: ResearchPlan,
        schema: DatasetSchema,
        snapshot: PageSnapshot,
        sample_fields: dict[str, Any],
    ) -> SiteExtractionBlueprint:
        """Learn reusable site-specific extraction rules from a sample detail page."""
        raise NotImplementedError

    def classify_borderline_links(
        self,
        objective: str,
        plan: ResearchPlan,
        candidates: list[BorderlineCandidate],
    ) -> list[str]:
        """Semantically verify a batch of ambiguous candidate links (strict precision)."""
        return []


# =====================================================================
# 1. GOOGLE GEMINI CLIENT (Free Tier Compatible, Strict Structured JSON)
# =====================================================================


class _GeminiKV(BaseModel):
    """Gemini-safe key/value pair (avoids unsupported dict[str, Any] response_schema)."""

    key: str
    value: str | None = None


class _GeminiListingPreview(BaseModel):
    url: str
    fields: list[_GeminiKV] = Field(default_factory=list)


class _GeminiPageEvaluation(BaseModel):
    page_kind: PageKind
    is_relevant: bool
    reason: str
    relevant_urls: list[str] = Field(default_factory=list)
    category_urls: list[str] = Field(default_factory=list)
    skipped_links: list[SkippedLink] = Field(default_factory=list)
    listing_previews: list[_GeminiListingPreview] = Field(default_factory=list)
    pagination_url: str | None = None
    pagination_handle: str | None = None


class _GeminiExtractionResult(BaseModel):
    is_relevant: bool
    reason: str
    fields: list[_GeminiKV] = Field(default_factory=list)


class _GeminiBlueprintOutput(BaseModel):
    """Gemini-safe structured output for learning a reusable site extraction blueprint."""

    relevance_keywords: list[str] = Field(default_factory=list)
    synonym_phrases: list[str] = Field(default_factory=list)
    exclude_keywords: list[str] = Field(default_factory=list)
    field_rules: list[FieldExtractionRule] = Field(default_factory=list)


class _GeminiBorderlineOutput(BaseModel):
    """Gemini-safe structured output for strict semantic filtering of ambiguous items."""

    approved_urls: list[str] = Field(default_factory=list)


def _extract_retry_delay_seconds(err_msg: str, attempt: int) -> float:
    """Parse Gemini's suggested retry delay, capped to avoid HTTP/MV3 timeouts."""
    match = re.search(r"retry(?:Delay| in)\s*[:=]?\s*['\"]?(\d+(?:\.\d+)?)s?", err_msg, re.I)
    if match:
        return max(1.0, min(float(match.group(1)) + 0.5, 8.0))
    return float(min(2 * (2**attempt), 8))


class GeminiLLMClient(LLMClient):
    """Live AI client powered by Google Gemini (`google-genai`) structured outputs."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-3.5-flash-lite",
        genai_client: Any | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        max_retries: int = 3,
    ) -> None:
        if genai_client is not None:
            self._client = genai_client
        else:
            from google import genai  # lazy import so mock mode works with zero SDK overhead

            self._client = genai.Client(api_key=api_key)
        self._model = model
        self._sleep = sleep_fn
        self._max_retries = max_retries

    @property
    def provider_name(self) -> Literal["mock", "gemini"]:
        return "gemini"

    def _generate_structured(
        self,
        *,
        system_instruction: str,
        user_payload: dict[str, Any],
        response_model: type[BaseModel],
    ) -> Any:
        from google.genai import types

        def _parse_json_text(raw_text: str) -> Any:
            cleaned = (raw_text or "").strip()
            if cleaned.startswith("```"):
                cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
                cleaned = re.sub(r"\s*```$", "", cleaned)
            return response_model.model_validate_json(cleaned or "{}")

        def _call_with_retry(use_response_schema: bool) -> Any:
            last_exc: Exception | None = None
            for attempt in range(self._max_retries):
                try:
                    if use_response_schema:
                        cfg = types.GenerateContentConfig(
                            system_instruction=system_instruction,
                            temperature=0.0,
                            response_mime_type="application/json",
                            response_schema=response_model,
                        )
                        contents = json.dumps(user_payload, ensure_ascii=False)
                    else:
                        schema_json = json.dumps(
                            response_model.model_json_schema(), ensure_ascii=False
                        )
                        cfg = types.GenerateContentConfig(
                            system_instruction=(
                                f"{system_instruction}\n\n"
                                "Return ONLY a valid JSON object strictly matching this JSON Schema:\n"
                                f"{schema_json}"
                            ),
                            temperature=0.0,
                            response_mime_type="application/json",
                        )
                        contents = json.dumps(user_payload, ensure_ascii=False)

                    response = self._client.models.generate_content(
                        model=self._model,
                        contents=contents,
                        config=cfg,
                    )
                    if use_response_schema and getattr(response, "parsed", None) is not None:
                        return response.parsed
                    return _parse_json_text(getattr(response, "text", "") or "{}")
                except Exception as exc:
                    last_exc = exc
                    msg = str(exc).lower()
                    is_transient = any(
                        tok in msg
                        for tok in (
                            "429",
                            "resource_exhausted",
                            "quota",
                            "rate limit",
                            "503",
                            "unavailable",
                        )
                    )
                    if not is_transient or attempt >= self._max_retries - 1:
                        raise
                    self._sleep(_extract_retry_delay_seconds(str(exc), attempt))

            assert last_exc is not None
            raise last_exc

        def _extract_replacement_model(err_text: str) -> str | None:
            """If Google retires a model and recommends a replacement in 404, adopt it."""
            rec = re.search(
                r"use\s+(?:models/)?(gemini-[a-z0-9._-]+)", err_text, flags=re.I
            )
            if rec:
                candidate = rec.group(1).strip(".,'\" ")
                if candidate and candidate != self._model:
                    return candidate
            if self._model != "gemini-3.5-flash-lite":
                return "gemini-3.5-flash-lite"
            return None

        def _run_with_schema_fallback() -> Any:
            try:
                return _call_with_retry(use_response_schema=True)
            except Exception as exc:
                msg = str(exc).lower()
                is_schema_reject = any(
                    tok in msg
                    for tok in (
                        "400",
                        "invalid_argument",
                        "too many states",
                        "response_schema",
                        "unknown name",
                        "schema",
                    )
                )
                if is_schema_reject:
                    # Fallback to JSON-mode prompt schema + strict Pydantic validation
                    return _call_with_retry(use_response_schema=False)
                raise

        try:
            return _run_with_schema_fallback()
        except Exception as exc:
            err_text = str(exc)
            low = err_text.lower()
            if "404" in low and ("not_found" in low or "model" in low or "no longer available" in low):
                replacement = _extract_replacement_model(err_text)
                if replacement:
                    self._model = replacement
                    return _run_with_schema_fallback()
            raise

    def plan_research(
        self, objective: str, snapshot: PageSnapshot
    ) -> PlanAndSchemaOutput:
        system_prompt = (
            "You are Dataloom, a general-purpose autonomous website research planner. "
            "Given a user's natural-language objective and a compact website snapshot, "
            "create (1) a concise ResearchPlan explaining how to discover relevant records "
            "on this site, and (2) a dynamic DatasetSchema with well-typed columns "
            "matching what the user asked for. "
            "IMPORTANT: "
            "1) If the user is ALREADY on a listing, category, or search-results page "
            "containing matching candidate links, set strategy='direct_listing' so Dataloom "
            "collects immediately without forcing an unnecessary site search. "
            "2) If starting on a homepage whose navigation_links or candidate_links ALREADY contain "
            "a dedicated category/collection link matching the user's objective (e.g. 'Turbo Intercooler (9)' "
            "-> '/category/turbo-intercooler'), prefer strategy='category_navigation' so Dataloom opens "
            "that exact category page directly instead of relying on a generic search box. "
            "3) Otherwise use strategy='site_search' when starting on a homepage with a search bar. "
            "Always include a primary name/title column and a 'source_url' column of type 'url'. "
            "When the user asks broadly for 'all details' or 'specifications', infer 4-7 sensible, "
            "clean individual columns appropriate to the requested items (e.g. Name, Part/Model Number, "
            "Material/Type, Compatibility/Applications, Key Specifications, Price, Source URL) rather than "
            "lumping everything into a single vague 'Description' column. "
            "Set topic_keywords to ONLY the 1-3 core defining words of the target item itself "
            "(NEVER generic container words like 'components', 'parts', 'products', 'items', 'details', "
            "'images', or spec labels like 'price' or 'PSI'). "
            "Never invent domain assumptions not grounded in the user's objective."
        )
        payload = {
            "objective": objective,
            "website": {
                "domain": snapshot.domain,
                "url": snapshot.url,
                "title": snapshot.title,
                "page_hint": snapshot.page_hint,
                "has_search_bar": bool(snapshot.search_inputs),
                "search_inputs": [s.model_dump() for s in snapshot.search_inputs[:5]],
                "navigation_links": [n.model_dump() for n in snapshot.navigation_links[:25]],
                "candidate_links": [c.model_dump() for c in snapshot.candidate_links[:30]],
            },
        }
        result: PlanAndSchemaOutput = self._generate_structured(
            system_instruction=system_prompt,
            user_payload=payload,
            response_model=PlanAndSchemaOutput,
        )
        _ensure_source_url_column(result.schema_def)
        return result

    def evaluate_page(
        self, objective: str, plan: ResearchPlan, snapshot: PageSnapshot
    ) -> PageEvaluation:
        system_prompt = (
            "You are Dataloom's strict relevance filter and navigation analyzer. "
            "Classify the current page (home, search, listing, detail, irrelevant). "
            "CRITICAL DISTINCTION between category_urls and relevant_urls: "
            "- Put links to matching CATEGORY / COLLECTION / ARCHIVE pages that LIST multiple matching "
            "items inside them (e.g. '/category/turbo-intercooler', '/collections/hoses') into `category_urls` "
            "(check BOTH navigation_links and candidate_links when on a homepage/hub!). "
            "- Put ONLY individual item detail pages into `relevant_urls`. "
            "- If you are ALREADY inside a dedicated category page matching the user's objective "
            "(e.g. '/category/turbo-intercooler'), ALL genuine product items listed in that category "
            "are relevant even if their individual titles use shortened names (like 'Intercooler Hose', "
            "'Turbo Charger Hose', or 'Hump Hose'). "
            "- On generic search pages or homepages, strictly SKIP accessories, sister categories, or "
            "items that only mention the topic after 'fits ...', 'for ...', or 'compatible with ...' "
            "(for example, when asked for hoses, SKIP fittings, pipe swivels, couplers, pump kits, "
            "clamps, tubes, or adapters even if their title says 'fits Hydraulic Hose and Couplings'). "
            "If this is a listing page, extract any partial preview fields visible in the cards "
            "into listing_previews as key/value pairs (e.g., key='__title__', key='__price__'). "
            "IMPORTANT: If pagination_controls contains a 'Next' or next-page link/button, "
            "ALWAYS populate pagination_url (for real links with href) or pagination_handle "
            "(for JS buttons/Load More controls where href is null) so Dataloom collects ALL pages, not just Page 1."
        )
        payload = {
            "objective": objective,
            "plan": plan.model_dump(),
            "page": {
                "url": snapshot.url,
                "title": snapshot.title,
                "page_hint": snapshot.page_hint,
                "navigation_links": [n.model_dump() for n in snapshot.navigation_links[:30]],
                "candidate_links": [c.model_dump() for c in snapshot.candidate_links[:200]],
                "pagination_controls": [p.model_dump() for p in snapshot.pagination_controls[:20]],
                "main_text_preview": snapshot.main_text[:4500],
            },
        }
        raw: _GeminiPageEvaluation = self._generate_structured(
            system_instruction=system_prompt,
            user_payload=payload,
            response_model=_GeminiPageEvaluation,
        )
        return PageEvaluation(
            page_kind=raw.page_kind,
            is_relevant=raw.is_relevant,
            reason=raw.reason,
            relevant_urls=raw.relevant_urls,
            category_urls=raw.category_urls,
            skipped_links=raw.skipped_links,
            listing_previews=[
                ListingPreview(
                    url=lp.url,
                    fields={kv.key: kv.value for kv in lp.fields if kv.value is not None},
                )
                for lp in raw.listing_previews
            ],
            pagination_url=raw.pagination_url,
            pagination_handle=raw.pagination_handle,
        )

    def extract_record(
        self, objective: str, schema: DatasetSchema, snapshot: PageSnapshot
    ) -> ExtractionResult:
        system_prompt = (
            "You are Dataloom's strict structured data extractor. "
            "First confirm whether this page's PRIMARY item genuinely IS what the user asked for — "
            "set is_relevant=false for accessories, fittings, couplers, kits, or items that only "
            "mention the topic in a sidebar, breadcrumb, or 'fits ...' compatibility clause. "
            "Return one {key, value} entry in `fields` for EVERY column key in `columns`. "
            "For list-type columns, join list items with newlines ('\\n'). "
            "Extract ONLY facts explicitly present in the provided page content or structured_blocks. "
            "NEVER invent, guess, or fabricate missing information — set value=null for unavailable fields."
        )
        payload = {
            "objective": objective,
            "columns": [c.model_dump() for c in schema.columns],
            "page": {
                "url": snapshot.url,
                "title": snapshot.title,
                "structured_blocks": snapshot.structured_blocks[:200],
                "main_text": snapshot.main_text[:20000],
            },
        }
        raw: _GeminiExtractionResult = self._generate_structured(
            system_instruction=system_prompt,
            user_payload=payload,
            response_model=_GeminiExtractionResult,
        )
        fields_dict: dict[str, Any] = {kv.key: kv.value for kv in raw.fields}
        return ExtractionResult(
            is_relevant=raw.is_relevant,
            reason=raw.reason,
            fields=fields_dict,
        )

    def synthesize_blueprint(
        self,
        objective: str,
        plan: ResearchPlan,
        schema: DatasetSchema,
        snapshot: PageSnapshot,
        sample_fields: dict[str, Any],
    ) -> SiteExtractionBlueprint:
        system_prompt = (
            "You are Dataloom's blueprint synthesizer. You are shown ONE sample detail page "
            "from a website plus the values already extracted from it. "
            "Produce a reusable FieldExtractionRule for EVERY non-URL column in `columns` so "
            "Dataloom can extract 1,000+ other pages on this exact same website locally without "
            "calling an LLM on every page. "
            "For each column, list exact keys from `structured_blocks` that contain its value, "
            "common `text_labels` (like 'Part Number', 'SKU', 'Diameter', 'Cooking Time') "
            "seen before ':' in `main_text`, set `from_title=true` if the primary name comes from "
            "the page title, set `multiline_section=true` if the field is a multi-line section "
            "(like Ingredients or Instructions), and optionally add a simple Python regex with "
            "1 capturing group if helpful. "
            "Set relevance_keywords to ONLY the 1-3 core defining words of the target item itself "
            "(e.g. ['hydraulic', 'hose'] or ['paneer']), NOT related accessories, NOT spec labels "
            "like 'PSI'/'NPT', and NOT broad modifiers like 'universal', 'part', or 'fits'. "
            "Set synonym_phrases to 0-5 genuine alternative names for the EXACT SAME item "
            "(e.g. ['hose assembly', 'flex hose', 'pressure hose'] — NEVER accessories or parent categories). "
            "Set exclude_keywords to 5-15 concrete nouns for commonly confused accessories, sister parts, "
            "or unrelated categories that MUST be rejected when they are the item's main product type "
            "(e.g. for hydraulic hoses: ['tube', 'coupler', 'coupling', 'adapter', 'fitting', 'cylinder', "
            "'bushing', 'manifold', 'o-ring', 'seal', 'clamp', 'reel', 'crimper', 'valve', 'pump', 'kit']). "
            "Never invent fake rules."
        )
        structured_keys: list[str] = []
        for block in snapshot.structured_blocks[:120]:
            for k in block.keys():
                if k not in structured_keys:
                    structured_keys.append(k)

        payload = {
            "objective": objective,
            "domain": snapshot.domain,
            "topic_keywords": plan.topic_keywords,
            "columns": [c.model_dump() for c in schema.columns],
            "sample_url": snapshot.url,
            "sample_title": snapshot.title,
            "sample_structured_keys": structured_keys,
            "sample_extracted_fields": [
                {"key": k, "value": None if v is None else str(v)[:300]}
                for k, v in sample_fields.items()
            ],
            "sample_main_text": snapshot.main_text[:8000],
        }
        raw: _GeminiBlueprintOutput = self._generate_structured(
            system_instruction=system_prompt,
            user_payload=payload,
            response_model=_GeminiBlueprintOutput,
        )
        return SiteExtractionBlueprint(
            domain=snapshot.domain,
            relevance_keywords=raw.relevance_keywords or plan.topic_keywords,
            synonym_phrases=raw.synonym_phrases,
            exclude_keywords=raw.exclude_keywords,
            field_rules=raw.field_rules,
            learned_from_urls=[snapshot.url],
        )

    def classify_borderline_links(
        self,
        objective: str,
        plan: ResearchPlan,
        candidates: list[BorderlineCandidate],
    ) -> list[str]:
        if not candidates:
            return []
        system_prompt = (
            "You are Dataloom's strict semantic precision filter. "
            "You are given a user's exact research objective and a batch of ambiguous candidate items "
            "found on a website whose titles did not strictly contain every keyword. "
            "Return in `approved_urls` ONLY the URLs of items that genuinely ARE what the user asked for "
            "(for example, valid synonyms, shortened titles, or items listed directly inside a dedicated "
            "matching category page indicated by `source_category`). "
            "STRICTLY REJECT accessories, fittings, tubes/rigid lines when hoses were asked, couplers, "
            "adapters, cylinders, bushings, kits, tools, navigation/policy links, unrelated sister categories, "
            "or items that merely say 'fits <target>' or mention the topic in passing. When in doubt, REJECT."
        )
        payload = {
            "objective": objective,
            "target_entity": plan.target_entity,
            "inclusion_criteria": plan.inclusion_criteria,
            "exclusion_criteria": plan.exclusion_criteria,
            "candidates": [
                {
                    "url": c.url,
                    "title": c.title[:160],
                    "snippet": c.snippet[:160],
                    "source_category": c.source_category,
                }
                for c in candidates[:40]
            ],
        }
        raw: _GeminiBorderlineOutput = self._generate_structured(
            system_instruction=system_prompt,
            user_payload=payload,
            response_model=_GeminiBorderlineOutput,
        )
        allowed = {c.url for c in candidates}
        return [u for u in raw.approved_urls if u in allowed]


# =====================================================================
# 2. GENERIC, DOMAIN-AGNOSTIC MOCK CLIENT (Zero Industry Hardcoding)
# =====================================================================

_STOP_WORDS = {
    "a", "an", "and", "all", "are", "available", "by", "collect", "containing",
    "data", "details", "each", "every", "extract", "find", "for", "from", "get",
    "in", "include", "including", "info", "information", "into", "is", "list",
    "matching", "of", "on", "or", "page", "pages", "related", "search", "site",
    "that", "the", "their", "this", "to", "website", "with", "within",
}


def _slugify(label: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
    return slug or "field"


def _title_case(phrase: str) -> str:
    acronyms = {"url", "sku", "id", "isbn", "doi", "psi", "bar", "api"}
    words = phrase.strip().split()
    out: list[str] = []
    for word in words:
        if word.lower() in acronyms:
            out.append(word.upper())
        else:
            out.append(word.capitalize())
    return " ".join(out)


def _infer_column_type(label: str) -> ColumnType:
    low = label.lower()
    if any(k in low for k in ("url", "link", "website", "href")):
        return "url"
    if any(k in low for k in ("price", "cost", "fee", "salary", "budget", "rent")):
        return "currency"
    if any(k in low for k in ("date", "published", "deadline", "year")):
        return "date"
    if any(
        k in low
        for k in (
            "ingredients",
            "features",
            "applications",
            "tags",
            "categories",
            "authors",
            "specifications",
            "specs",
        )
    ):
        return "list"
    if any(k in low for k in ("servings", "rating", "count", "quantity", "score", "bedrooms")):
        return "number"
    if any(k in low for k in ("available", "in stock", "verified", "remote", "free")):
        return "boolean"
    return "text"


_GENERIC_CONTAINER_NOUNS = {
    "item", "items", "product", "products", "component", "components", "part", "parts",
    "recipe", "recipes", "listing", "listings", "detail", "details", "image", "images",
    "photo", "photos", "picture", "pictures", "result", "results", "entry", "entries",
    "record", "records", "post", "posts", "article", "articles", "book", "books",
    "event", "events", "paper", "papers", "tool", "tools", "property", "properties",
    "software", "excel", "sheet", "spreadsheet",
}


def _extract_target_and_keywords(objective: str) -> tuple[str, list[str]]:
    """Infer target subject & topic keywords purely from the user's natural language."""
    # Capture the subject clause before "on this website" / "from this" / "and collect" / "."
    subject_match = re.search(
        r"(?:find|collect|get|search(?:\s+for)?|extract|list)\s+(?:all\s+)?(?:available\s+|upcoming\s+)?(.+?)(?:\s+(?:available\s+)?(?:on|from)\s+this\s+(?:web)?site|\s+and\s+(?:collect|extract|compare|get)|\.|$)",
        objective,
        flags=re.IGNORECASE,
    )
    target_phrase = subject_match.group(1).strip(" ,.;:") if subject_match else objective[:60].strip()
    tokens = [
        tok
        for tok in re.findall(r"[a-zA-Z0-9]+", target_phrase.lower())
        if tok not in _STOP_WORDS and len(tok) >= 3
    ]
    if not tokens:
        tokens = [
            tok
            for tok in re.findall(r"[a-zA-Z0-9]+", objective.lower())
            if tok not in _STOP_WORDS and len(tok) >= 3
        ][:4]

    deduped: list[str] = []
    for tok in tokens:
        if tok not in deduped:
            deduped.append(tok)

    # Prefer specific distinguishing topic words over generic container nouns when both exist
    specific = [tok for tok in deduped if tok not in _GENERIC_CONTAINER_NOUNS]
    keywords = specific if specific else deduped
    return target_phrase or "Matching Records", keywords[:6]


def _extract_requested_columns(objective: str, target_entity: str) -> list[ColumnSchema]:
    """Parse requested fields from natural language without any hardcoded vertical schemas."""
    # Look for "collect (their) X, Y, and Z" or "compare their X and Y"
    attr_match = re.search(
        r"(?:collect|extract|include|capture|gather|compare)\s+(?:their\s+|the\s+|all\s+)?(.+?)(?:\.|$)",
        objective,
        flags=re.IGNORECASE,
    )

    raw_items: list[str] = []
    if attr_match:
        attr_clause = attr_match.group(1)
        # Split on commas and final "and"
        parts = re.split(r",|\band\b", attr_clause, flags=re.IGNORECASE)
        for part in parts:
            cleaned = re.sub(
                r"^(?:their|the|all|its|compatible)\s+", "", part.strip(" .;:"), flags=re.IGNORECASE
            ).strip()
            if cleaned and len(cleaned) <= 50:
                raw_items.append(cleaned)

    columns: list[ColumnSchema] = []
    seen_keys: set[str] = set()

    # Ensure there's always a primary title/name column first if the user didn't name one
    has_name_col = any(
        any(w in item.lower() for w in ("name", "title")) for item in raw_items
    )
    if not has_name_col:
        base_label = f"{_title_case(target_entity.split()[0])} Name" if target_entity else "Name"
        key = _slugify(base_label)
        seen_keys.add(key)
        columns.append(
            ColumnSchema(
                key=key,
                label=base_label,
                type="text",
                description="Primary title or name of the matching record.",
                required=True,
            )
        )

    for item in raw_items:
        # Normalize plural "names" / "prices" / "diameters" on singular-row headers cleanly
        label = _title_case(item)
        singular_map = {
            "Names": "Name",
            "Titles": "Title",
            "Prices": "Price",
            "Codes": "Code",
            "Diameters": "Diameter",
            "Materials": "Material",
            "Ratings": "Rating",
            "Lengths": "Length",
            "Dates": "Date",
            "Venues": "Venue",
            "Links": "Link",
            "Descriptions": "Description",
        }
        words = label.split()
        if words and words[-1] in singular_map:
            words[-1] = singular_map[words[-1]]
            label = " ".join(words)

        key = _slugify(label)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        columns.append(
            ColumnSchema(
                key=key,
                label=label,
                type=_infer_column_type(label),
                description=f"Extracted {label.lower()} from the page.",
                required=(len(columns) == 0),
            )
        )

    if len(columns) == 1:
        # If user didn't list explicit attributes, add a generic Summary column
        columns.append(
            ColumnSchema(
                key="summary",
                label="Summary",
                type="text",
                description="Key details matching the research objective.",
            )
        )

    return columns


def _ensure_source_url_column(schema: DatasetSchema) -> None:
    # Align column sheet_names to primary_sheet when no distinct related sheets exist
    # so Gemini's custom primary_sheet name never splits or hides rows during Excel export.
    if not schema.related_sheets:
        primary = schema.primary_sheet or "Results"
        for col in schema.columns:
            col.sheet_name = primary

    if not any(c.key == "source_url" or c.type == "url" for c in schema.columns):
        schema.columns.append(
            ColumnSchema(
                key="source_url",
                label="Source URL",
                type="url",
                description="Original webpage URL where this record was collected.",
                required=True,
                sheet_name=schema.primary_sheet,
            )
        )


def _token_variants(word: str) -> set[str]:
    """Basic morphological variants (singular/plural) for generic keyword matching."""
    w = word.lower().strip()
    variants = {w}
    if w.endswith("ies") and len(w) > 4:
        variants.add(w[:-3] + "y")
    elif w.endswith("es") and len(w) > 4:
        variants.add(w[:-2])
        variants.add(w[:-1])
    elif w.endswith("s") and len(w) > 3:
        variants.add(w[:-1])
    else:
        variants.add(w + "s")
    return variants


def _keyword_match_score(text: str, keywords: list[str]) -> tuple[int, list[str]]:
    low_words = set(re.findall(r"[a-z0-9]+", text.lower()))
    collapsed = re.sub(r"[^a-z0-9]+", "", text.lower())
    matched: list[str] = []
    for kw in keywords:
        variants = _token_variants(kw)
        if variants & low_words:
            matched.append(kw)
            continue
        # Prefix match for compound stems >= 4 chars (e.g. 'turbo' -> 'turbocharger')
        if any(len(v) >= 4 and any(w.startswith(v) for w in low_words) for v in variants):
            matched.append(kw)
            continue
        # Hyphen/space-collapsed match for longer compound words (e.g. 'intercooler' -> 'inter cooler' / 'inter-cooler')
        clean_kw = re.sub(r"[^a-z0-9]+", "", kw.lower())
        if len(clean_kw) >= 7 and clean_kw in collapsed:
            matched.append(kw)
    return len(matched), matched


def _strip_sidebar_recommendations(text: str) -> str:
    """Drop trailing 'Related / Recommended / You may also like' boilerplate before relevance checks."""
    cutoff = re.search(
        r"(?:^|\n)\s*(?:you may also like|recommended(?: for you)?|related (?:items|posts|recipes|products)|customers also viewed)\b",
        text,
        flags=re.IGNORECASE,
    )
    return text[: cutoff.start()].strip() if cutoff else text


class MockLLMClient(LLMClient):
    """Deterministic, domain-agnostic mock AI client for free offline dev & testing."""

    @property
    def provider_name(self) -> Literal["mock", "gemini"]:
        return "mock"

    def plan_research(
        self, objective: str, snapshot: PageSnapshot
    ) -> PlanAndSchemaOutput:
        target_entity, keywords = _extract_target_and_keywords(objective)
        columns = _extract_requested_columns(objective, target_entity)
        dataset_name = _title_case(f"{target_entity} Research")[:80]
        primary_sheet = _title_case(target_entity)[:31] or "Results"

        schema = DatasetSchema(
            dataset_name=dataset_name,
            primary_sheet=primary_sheet,
            columns=[c.model_copy(update={"sheet_name": primary_sheet}) for c in columns],
        )
        _ensure_source_url_column(schema)

        search_query = " ".join(keywords[:3]) if keywords else target_entity
        has_search = bool(snapshot.search_inputs)
        # If the user already opened a listing/search page with matching items, harvest directly!
        already_on_listing = snapshot.page_hint in ("listing", "search") and bool(
            snapshot.candidate_links
        )
        strategy: Literal["site_search", "category_navigation", "direct_listing", "single_page"]
        if already_on_listing:
            strategy = "direct_listing"
            discovery_step = ResearchStepPlan(
                step_number=1,
                action="inspect_listing",
                description="Inspect matching items listed directly on the current page.",
            )
        elif has_search:
            strategy = "site_search"
            discovery_step = ResearchStepPlan(
                step_number=1,
                action="search",
                description=f"Use the website search bar to search for '{search_query}'.",
            )
        elif snapshot.candidate_links:
            strategy = "direct_listing"
            discovery_step = ResearchStepPlan(
                step_number=1,
                action="inspect_listing",
                description="Inspect matching items listed on the current page.",
            )
        else:
            strategy = "category_navigation"
            discovery_step = ResearchStepPlan(
                step_number=1,
                action="navigate_categories",
                description="Follow relevant navigation categories to locate matching listings.",
            )

        steps = [
            discovery_step,
            ResearchStepPlan(
                step_number=2,
                action="filter_results",
                description=f"Filter links and listings to keep only pages matching '{target_entity}'.",
            ),
            ResearchStepPlan(
                step_number=3,
                action="paginate_and_visit_details",
                description="Follow pagination and open individual detail pages for complete attributes.",
            ),
            ResearchStepPlan(
                step_number=4,
                action="extract_merge_dedupe",
                description=(
                    f"Extract {', '.join(c.label for c in schema.columns[:6])}, "
                    "merge listing and detail data, remove duplicates, and prepare Excel export."
                ),
            ),
        ]

        plan = ResearchPlan(
            objective_summary=objective.strip(),
            target_entity=target_entity,
            topic_keywords=keywords,
            inclusion_criteria=[f"Directly matches '{target_entity}' in title or main content."],
            exclusion_criteria=[
                "Unrelated catalog items.",
                "Pages mentioning the topic only in sidebars or related recommendations.",
            ],
            suggested_search_queries=[search_query] if search_query else [],
            strategy=strategy,
            steps=steps,
        )
        return PlanAndSchemaOutput(plan=plan, schema_def=schema)

    def evaluate_page(
        self, objective: str, plan: ResearchPlan, snapshot: PageSnapshot
    ) -> PageEvaluation:
        keywords = plan.topic_keywords or _extract_target_and_keywords(objective)[1]
        min_matches = max(1, min(len(keywords), 2 if len(keywords) >= 2 else 1))

        # Check candidate links (ignoring sidebar/footer recommendations)
        relevant_urls: list[str] = []
        skipped_links: list[SkippedLink] = []
        previews: list[ListingPreview] = []

        for link in snapshot.candidate_links:
            if not link.href:
                continue
            if link.section in ("sidebar", "footer"):
                skipped_links.append(
                    SkippedLink(
                        url=link.href,
                        reason=f"Skipped {link.section} recommendation link '{link.text}'.",
                    )
                )
                continue

            combined_text = f"{link.text} {link.snippet}"
            score, matched = _keyword_match_score(combined_text, keywords)
            # Require at least one strong topic match; if multi-word topic (e.g. agricultural hoses),
            # require full match OR primary noun match without contradicting domain
            if score >= min_matches or (len(keywords) == 1 and score == 1):
                relevant_urls.append(link.href)
                preview_fields: dict[str, Any] = {}
                if link.text.strip():
                    preview_fields["__title__"] = link.text.strip()
                price_match = re.search(r"(?:₹|\$|€|£)\s?\d[\d,]*(?:\.\d{1,2})?", link.snippet)
                if price_match:
                    preview_fields["__price__"] = price_match.group(0)
                if preview_fields:
                    previews.append(ListingPreview(url=link.href, fields=preview_fields))
            else:
                skipped_links.append(
                    SkippedLink(
                        url=link.href,
                        reason=(
                            f"Low relevance for '{plan.target_entity}' "
                            f"(matched {matched or ['none']} in '{link.text}')."
                        ),
                    )
                )

        # Pagination detection (both link hrefs and JS "Load More" buttons)
        pagination_url = None
        pagination_handle = None
        for ctrl in snapshot.pagination_controls:
            label = f"{ctrl.text} {ctrl.aria_label or ''}".lower()
            if any(
                tok in label
                for tok in ("next", "more", "show more", "load more", "page 2", "page 3", "›", "»")
            ):
                pagination_url = ctrl.href
                pagination_handle = ctrl.handle
                break

        # Classify page kind
        page_kind = snapshot.page_hint
        if page_kind == "unknown":
            if snapshot.candidate_links and (relevant_urls or skipped_links):
                page_kind = "listing"
            elif snapshot.main_text.strip() or snapshot.structured_blocks:
                page_kind = "detail"
            else:
                page_kind = "home"

        if page_kind in ("listing", "search", "home"):
            return PageEvaluation(
                page_kind=page_kind,
                is_relevant=True,
                reason=(
                    f"Found {len(relevant_urls)} relevant link(s) and "
                    f"skipped {len(skipped_links)} unrelated link(s)."
                ),
                relevant_urls=relevant_urls,
                skipped_links=skipped_links,
                listing_previews=previews,
                pagination_url=pagination_url,
                pagination_handle=pagination_handle,
            )

        # For detail pages, verify the PRIMARY content (excluding sidebars) matches the topic
        primary_body = _strip_sidebar_recommendations(snapshot.main_text)
        primary_text = f"{snapshot.title}\n{primary_body}"
        score, matched = _keyword_match_score(primary_text, keywords)
        if score >= min_matches:
            return PageEvaluation(
                page_kind="detail",
                is_relevant=True,
                reason=f"Detail page matches topic keywords: {', '.join(matched)}.",
            )

        return PageEvaluation(
            page_kind="irrelevant",
            is_relevant=False,
            reason=(
                f"Page '{snapshot.title}' does not primarily match '{plan.target_entity}' "
                f"(matched {matched or ['none']})."
            ),
        )

    def extract_record(
        self, objective: str, schema: DatasetSchema, snapshot: PageSnapshot
    ) -> ExtractionResult:
        target_entity, keywords = _extract_target_and_keywords(objective)
        primary_body = _strip_sidebar_recommendations(snapshot.main_text)
        primary_text = f"{snapshot.title}\n{primary_body}"

        min_matches = max(1, min(len(keywords), 2 if len(keywords) >= 2 else 1))
        score, matched = _keyword_match_score(primary_text, keywords)
        if score < min_matches:
            return ExtractionResult(
                is_relevant=False,
                reason=(
                    f"Rejected page '{snapshot.title}': insufficient topic match for "
                    f"'{target_entity}'."
                ),
                fields={},
            )

        # Parse generic Label: Value pairs and section blocks from visible content
        kv_pairs: dict[str, str] = {}
        for block in snapshot.structured_blocks:
            for k, v in block.items():
                if k and v:
                    kv_pairs[k.strip().lower()] = v.strip()

        lines = primary_body.splitlines()
        current_section: str | None = None
        section_lines: dict[str, list[str]] = {}

        for raw_line in lines:
            line = raw_line.strip()
            if not line:
                continue
            kv_match = re.match(r"^([A-Za-z][A-Za-z0-9 /\-()]{1,40})\s*:\s*(.+)$", line)
            if kv_match:
                label_key = kv_match.group(1).strip().lower()
                val = kv_match.group(2).strip()
                kv_pairs[label_key] = val
                current_section = None
                continue

            heading_match = re.match(r"^#{1,4}\s*(.+?)\s*$", line) or re.match(
                r"^([A-Za-z][A-Za-z0-9 /\-]{1,35})\s*:\s*$", line
            )
            if heading_match:
                current_section = heading_match.group(1).strip().lower()
                section_lines.setdefault(current_section, [])
                continue

            if current_section is not None:
                section_lines[current_section].append(line)

        for sec, sec_vals in section_lines.items():
            if sec_vals and sec not in kv_pairs:
                kv_pairs[sec] = "\n".join(sec_vals)

        extracted: dict[str, Any] = {}
        for idx, col in enumerate(schema.columns):
            if col.key == "source_url" or col.type == "url":
                extracted[col.key] = snapshot.url
                continue

            # Primary name/title column defaults to cleaned page title if not explicitly keyed
            col_tokens = _column_match_tokens(col)
            matched_val = _find_matching_kv(col_tokens, kv_pairs)

            if matched_val is None and idx == 0 and any(
                tok in col.key.lower() for tok in ("name", "title")
            ):
                # Strip site suffix like " - SupplierSite" or " | RecipeHub"
                clean_title = re.split(r"\s+[\-|–|]\s+", snapshot.title.strip())[0].strip()
                matched_val = clean_title or None

            if matched_val is None and col.type == "currency":
                price_match = re.search(
                    r"(?:₹|\$|€|£)\s?\d[\d,]*(?:\.\d{1,2})?", primary_body
                )
                if price_match:
                    matched_val = price_match.group(0)

            extracted[col.key] = matched_val  # Stays None if unavailable — never fabricated!

        return ExtractionResult(
            is_relevant=True,
            reason=f"Extracted grounded fields (matched keywords: {', '.join(matched)}).",
            fields=extracted,
        )

    def synthesize_blueprint(
        self,
        objective: str,
        plan: ResearchPlan,
        schema: DatasetSchema,
        snapshot: PageSnapshot,
        sample_fields: dict[str, Any],
    ) -> SiteExtractionBlueprint:
        """Deterministically synthesize a reusable site blueprint from the sample page."""
        _, keywords = _extract_target_and_keywords(objective)
        rules: list[FieldExtractionRule] = []

        # Collect actual keys observed in structured_blocks & main_text on this sample page
        observed_block_keys: list[str] = []
        for block in snapshot.structured_blocks:
            for k in block.keys():
                if k.strip():
                    observed_block_keys.append(k.strip())

        observed_text_labels: list[str] = []
        observed_sections: set[str] = set()
        for raw_line in snapshot.main_text.splitlines():
            line = raw_line.strip()
            kv_m = re.match(r"^([A-Za-z][A-Za-z0-9 /\-()]{1,40})\s*:\s*(.+)$", line)
            if kv_m:
                observed_text_labels.append(kv_m.group(1).strip())
                continue
            sec_m = re.match(r"^#{1,4}\s*(.+?)\s*$", line) or re.match(
                r"^([A-Za-z][A-Za-z0-9 /\-]{1,35})\s*:\s*$", line
            )
            if sec_m:
                observed_sections.add(sec_m.group(1).strip().lower())

        for idx, col in enumerate(schema.columns):
            if col.key == "source_url" or col.type == "url":
                continue

            col_tokens = _column_match_tokens(col)
            matched_block_keys = [
                k
                for k in observed_block_keys
                if _find_matching_kv(col_tokens, {k.lower(): "1"}) is not None
            ]
            matched_labels = [
                lbl
                for lbl in observed_text_labels
                if _find_matching_kv(col_tokens, {lbl.lower(): "1"}) is not None
            ]
            # Always include the column's own label & key words as fallback labels
            if col.label not in matched_labels:
                matched_labels.append(col.label)

            from_title = idx == 0 and any(
                tok in col.key.lower() for tok in ("name", "title")
            )
            is_multiline = col.type == "list" or any(
                _find_matching_kv(col_tokens, {sec: "1"}) is not None
                for sec in observed_sections
            )
            regex_pattern = (
                r"((?:₹|\$|€|£)\s?\d[\d,]*(?:\.\d{1,2})?)"
                if col.type == "currency"
                else None
            )

            rules.append(
                FieldExtractionRule(
                    column_key=col.key,
                    structured_block_keys=list(dict.fromkeys(matched_block_keys)),
                    text_labels=list(dict.fromkeys(matched_labels)),
                    regex_pattern=regex_pattern,
                    from_title=from_title,
                    multiline_section=is_multiline,
                )
            )

        return SiteExtractionBlueprint(
            domain=snapshot.domain,
            relevance_keywords=plan.topic_keywords or keywords,
            field_rules=rules,
            learned_from_urls=[snapshot.url],
        )


def _column_match_tokens(col: ColumnSchema) -> set[str]:
    words = re.findall(r"[a-z0-9]+", f"{col.key} {col.label}".lower())
    tokens: set[str] = set()
    for w in words:
        if w not in {"product", "item", "recipe", "compatible"} or len(words) == 1:
            tokens |= _token_variants(w)
    return tokens or {col.key.lower()}


def _find_matching_kv(col_tokens: set[str], kv_pairs: dict[str, str]) -> str | None:
    best_score = 0
    best_val: str | None = None
    for raw_key, val in kv_pairs.items():
        key_words = set(re.findall(r"[a-z0-9]+", raw_key.lower()))
        expanded_key: set[str] = set()
        for kw in key_words:
            expanded_key |= _token_variants(kw)
        overlap = len(col_tokens & expanded_key)
        if overlap > best_score:
            best_score = overlap
            best_val = val
    return best_val if best_score > 0 else None


def build_llm_client(
    settings: Settings,
    *,
    override_api_key: str | None = None,
) -> LLMClient:
    """Factory selecting per-session BYOK Gemini, server Gemini, or labeled Mock Mode."""
    if override_api_key and override_api_key.strip():
        return GeminiLLMClient(
            api_key=override_api_key.strip(),
            model=settings.gemini_model,
        )
    if settings.effective_llm_provider == "gemini":
        return GeminiLLMClient(
            api_key=settings.gemini_api_key.strip(),
            model=settings.gemini_model,
        )
    return MockLLMClient()

