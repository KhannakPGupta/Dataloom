"""Data quality, URL canonicalization, record merging, deduplication, and validation."""

import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse
from uuid import uuid4

from app.models.research import ColumnSchema, ColumnType, DatasetSchema, ExtractedRecord

_TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
    "ref",
    "ref_src",
}

_EMPTY_SENTINELS = {
    "",
    "n/a",
    "na",
    "none",
    "null",
    "unknown",
    "unavailable",
    "not available",
    "not specified",
    "-",
    "--",
    "—",
}


def canonicalize_url(url: str, base_url: str | None = None) -> str:
    """Normalize navigable URLs by removing fragments and tracking params while preserving origin."""
    resolved = urljoin(base_url, url.strip()) if base_url else url.strip()
    parsed = urlparse(resolved)
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    if path != "/" and path.endswith("/"):
        path = path[:-1]

    filtered_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS
    ]
    filtered_query.sort()
    query = urlencode(filtered_query)
    return urlunparse((scheme, netloc, path, "", query, ""))


_INDEX_SUFFIX_RE = re.compile(r"/index(?:\.(?:html?|php|aspx?))?$", re.IGNORECASE)


def dedupe_url_key(url: str, base_url: str | None = None) -> str:
    """Build a strict deduplication key ignoring http/https, leading www., and /index suffixes.

    Unlike canonicalize_url() (which keeps exact origin for same-origin browser fetch()),
    dedupe_url_key() collapses cosmetic URL variants so pages are never visited or
    extracted twice and redirect lookups always hit.
    """
    canon = canonicalize_url(url, base_url=base_url)
    parsed = urlparse(canon)
    scheme = "https" if parsed.scheme in ("http", "https") else parsed.scheme
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parsed.path or "/"
    if path != "/":
        stripped = _INDEX_SUFFIX_RE.sub("", path)
        path = stripped or "/"
    return urlunparse((scheme, netloc, path, "", parsed.query, ""))


def extract_domain(url: str) -> str:
    """Extract normalized lowercase domain without leading www."""
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def same_domain(url: str, target_domain: str) -> bool:
    """Return True if url belongs to target_domain (ignoring www. differences)."""
    target = target_domain.lower().removeprefix("www.")
    host = extract_domain(url)
    return bool(host) and (host == target or host.endswith(f".{target}"))


def _clean_whitespace(value: str) -> str:
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in value.splitlines()]
    non_empty = [line for line in lines if line]
    return "\n".join(non_empty).strip()


def normalize_field_value(raw_value: Any, col_type: ColumnType) -> tuple[Any, str | None]:
    """Clean and validate one field value without ever inventing missing data."""
    if raw_value is None:
        return None, None

    if isinstance(raw_value, str):
        cleaned = _clean_whitespace(raw_value)
        if cleaned.lower() in _EMPTY_SENTINELS:
            return None, None
        value: Any = cleaned
    else:
        value = raw_value

    if col_type == "text" or col_type == "date":
        if isinstance(value, list):
            joined = ", ".join(str(v).strip() for v in value if str(v).strip())
            return (joined or None), None
        return str(value).strip() or None, None

    if col_type == "url":
        text = str(value).strip()
        if not text:
            return None, None
        if not re.match(r"^https?://", text, flags=re.IGNORECASE):
            return text, "URL does not start with http:// or https://"
        return text, None

    if col_type == "currency":
        text = str(value).strip()
        text = re.sub(r"([₹$€£])\s+(\d)", r"\1\2", text)
        return text, None

    if col_type == "number":
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value, None
        text = str(value).replace(",", "").strip()
        match = re.search(r"-?\d+(?:\.\d+)?", text)
        if not match:
            return text, f"Expected numeric value, kept original '{text}'"
        num_str = match.group(0)
        return (float(num_str) if "." in num_str else int(num_str)), None

    if col_type == "boolean":
        if isinstance(value, bool):
            return value, None
        lowered = str(value).strip().lower()
        if lowered in {"true", "yes", "1", "available", "in stock"}:
            return True, None
        if lowered in {"false", "no", "0", "unavailable", "out of stock"}:
            return False, None
        return lowered, f"Uncertain boolean value '{value}'"

    if col_type == "list":
        if isinstance(value, list):
            items = [_clean_whitespace(str(item)) for item in value]
        else:
            items = [
                _clean_whitespace(part.lstrip("•-* "))
                for part in re.split(r"[\n;•]+", str(value))
            ]
        deduped: list[str] = []
        seen: set[str] = set()
        for item in items:
            if item and item.lower() not in _EMPTY_SENTINELS and item.lower() not in seen:
                seen.add(item.lower())
                deduped.append(item)
        return (deduped or None), None

    return value, None


def _slug_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


_CODE_COL_RE = re.compile(
    r"(?:^|_)(?:code|sku|isbn|doi|id|mpn|item_no|item_number|part_no|part_number|product_code|model_number)(?:$|_)",
    re.IGNORECASE,
)


def build_entity_key(
    normalized_data: dict[str, Any],
    schema: DatasetSchema,
    canonical_url: str,
) -> str:
    """Create a stable entity key for deduplication across listing & detail pages."""
    # Prefer an explicit unique code/SKU/part-number column (strict word/token boundary
    # so columns like 'width', 'inside_diameter', 'fluid', or 'guide' NEVER falsely match 'id'!)
    code_candidates = [
        col.key
        for col in schema.columns
        if _CODE_COL_RE.search(col.key) and "url" not in col.key.lower()
    ]
    for key in code_candidates:
        val = normalized_data.get(key)
        if val is not None and not isinstance(val, (bool, list, dict)) and str(val).strip():
            return f"code:{_slug_key(str(val))}"

    name_candidates = [
        col.key
        for col in schema.columns
        if col.type == "text" and col.key != "source_url"
    ]
    for key in name_candidates:
        val = normalized_data.get(key)
        if isinstance(val, str) and len(val.strip()) >= 3:
            name_slug = _slug_key(val)
            # If two distinct SKUs share a short generic title (e.g. 'POWER STEERING HOSE'
            # at /power-steering-hose-lr2162 vs /power-steering-hose-flr2161) and no explicit
            # SKU column was extracted, preserve any distinct alphanumeric model/SKU token
            # from the URL slug so they never silently collapse into 1 row.
            path_slug = urlparse(canonical_url).path.rstrip("/").split("/")[-1].lower()
            sku_tokens = re.findall(r"(?:[a-z]{1,5}\d{2,}|\d{3,}[a-z]{0,4})", path_slug)
            if sku_tokens and len(val.strip().split()) <= 4:
                return f"name:{name_slug}::sku:{sku_tokens[-1]}"
            return f"name:{name_slug}"

    return f"url:{canonical_url}"


def merge_and_validate_record(
    *,
    existing: ExtractedRecord | None,
    new_raw_fields: dict[str, Any],
    source_url: str,
    schema: DatasetSchema,
    sheet_name: str | None = None,
    image_url: str | None = None,
) -> ExtractedRecord:
    """Merge listing + detail fields cleanly, validate types, and track missing values."""
    target_sheet = sheet_name or schema.primary_sheet
    col_map: dict[str, ColumnSchema] = {c.key: c for c in schema.columns}
    canonical = canonicalize_url(source_url)

    merged_raw: dict[str, Any] = dict(existing.raw_data) if existing else {}
    merged_data: dict[str, Any] = dict(existing.data) if existing else {}
    warnings: list[str] = []

    for col in schema.columns:
        key = col.key
        incoming_raw = new_raw_fields.get(key)
        if key == "source_url" and not incoming_raw:
            incoming_raw = source_url

        if incoming_raw is not None:
            normalized_val, warn = normalize_field_value(incoming_raw, col.type)
            if warn:
                warnings.append(f"{col.label}: {warn}")
            if normalized_val is not None:
                # Prefer richer detail values over shorter listing previews
                prev_val = merged_data.get(key)
                if prev_val is None or _is_richer(normalized_val, prev_val):
                    merged_data[key] = normalized_val
                    merged_raw[key] = incoming_raw

        if key not in merged_data:
            merged_data[key] = None

    # Preserve any extra non-schema keys if already present on existing edits
    for k, v in new_raw_fields.items():
        if k not in col_map and v is not None and k not in merged_data:
            merged_data[k] = v
            merged_raw[k] = v

    missing_fields = [
        col.label
        for col in schema.columns
        if merged_data.get(col.key) is None
    ]

    urls = list(existing.source_urls) if existing else []
    if source_url and source_url not in urls:
        urls.append(source_url)

    entity_key = (
        existing.entity_key
        if existing is not None
        else build_entity_key(merged_data, schema, canonical)
    )

    resolved_image_url = image_url or (existing.image_url if existing else None)

    return ExtractedRecord(
        id=existing.id if existing else str(uuid4()),
        sheet_name=target_sheet,
        entity_key=entity_key,
        data=merged_data,
        raw_data=merged_raw,
        source_urls=urls,
        image_url=resolved_image_url,
        missing_fields=missing_fields,
        validation_warnings=warnings,
        extracted_at=datetime.now(timezone.utc),
    )


def _is_richer(new_val: Any, old_val: Any) -> bool:
    """Return True when new_val provides at least as much detail as old_val."""
    if isinstance(new_val, list) and isinstance(old_val, list):
        return len(new_val) >= len(old_val)
    if isinstance(new_val, str) and isinstance(old_val, str):
        return len(new_val) >= len(old_val)
    return True

