"""Deterministic site-blueprint evaluator & extractor (0 LLM calls per row)."""

from collections import Counter
import re
from typing import Any
from urllib.parse import urlparse

from app.engine.llm_client import (
    BorderlineCandidate,
    ExtractionResult,
    ListingPreview,
    PageEvaluation,
    SkippedLink,
    _column_match_tokens,
    _find_matching_kv,
    _keyword_match_score,
    _strip_sidebar_recommendations,
)
from app.engine.normalizer import canonicalize_url, dedupe_url_key
from app.models.research import (
    DatasetSchema,
    FieldExtractionRule,
    PageSnapshot,
    ResearchPlan,
    SiteExtractionBlueprint,
)

_PRICE_RE = re.compile(r"(?:₹|\$|€|£)\s?\d[\d,]*(?:\.\d{1,2})?")
_EXCLUDE_PATH_HINTS = (
    "/cart",
    "/checkout",
    "/login",
    "/signin",
    "/signup",
    "/register",
    "/account",
    "/privacy",
    "/terms",
    "/contact",
    "/about",
)


def learn_detail_url_substrings(urls: list[str]) -> list[str]:
    """Infer common detail-page URL path prefixes (e.g. '/products/', '/recipes/') from samples."""
    prefixes: Counter[str] = Counter()
    for url in urls:
        parsed = urlparse(url)
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2:
            prefixes[f"/{parts[0].lower()}/"] += 1
        elif len(parts) == 1 and "." in parts[0]:
            # Single-segment paths like /hose-101.html
            continue
    return [pref for pref, count in prefixes.most_common(4) if count >= 1]


def _url_matches_any(url: str, patterns: list[str]) -> bool:
    low = url.lower()
    return any(p.lower() in low for p in patterns if p)


def _is_likely_detail_page(
    snapshot: PageSnapshot, blueprint: SiteExtractionBlueprint | None
) -> bool:
    """Fast check whether a fetched page is a detail page (skipping listing evaluation)."""
    if snapshot.page_hint == "detail":
        return True
    if snapshot.page_hint in ("listing", "search", "home"):
        return False
    if snapshot.pagination_controls:
        return False
    if blueprint and blueprint.detail_url_substrings:
        if _url_matches_any(snapshot.url, blueprint.detail_url_substrings):
            return True
    return len(snapshot.candidate_links) < 6 and (
        len(snapshot.main_text) >= 120 or len(snapshot.structured_blocks) >= 2
    )


_COMPAT_CLAUSE_RE = re.compile(
    r"\b(?:fits|compatible with|designed for|replacement for)\b.*$",
    re.IGNORECASE,
)


def _strip_compatibility_clause(text: str) -> str:
    """Strip trailing 'fits ...' / 'compatible with ...' phrases when a real product name precedes them.

    Prevents accessories like '1/2\" Quick Coupler fits Hydraulic Hose and Couplings' from
    falsely matching 'hydraulic hose', while keeping 'Hydraulic Hose 96\" ... fits ...' intact.
    """
    m = _COMPAT_CLAUSE_RE.search(text)
    if not m:
        return text
    prefix = text[: m.start()].strip(" -,;:|")
    if len(prefix.split()) >= 2:
        return prefix
    return text


def _normalize_keywords(raw_keywords: list[str]) -> list[str]:
    """Split multi-word phrases (e.g. 'hydraulic hose') into clean tokens, dropping generic container nouns."""
    stop = {
        "the", "and", "for", "with", "all", "from", "this", "that", "on", "of", "in", "to",
        "component", "components", "part", "parts", "product", "products", "item", "items",
        "detail", "details", "image", "images", "photo", "photos", "picture", "pictures",
        "spec", "specs", "specification", "specifications", "excel", "sheet", "list", "info",
    }
    out: list[str] = []
    for kw in raw_keywords:
        for tok in re.findall(r"[a-z0-9]+", kw.lower()):
            if len(tok) >= 3 and tok not in stop and tok not in out:
                out.append(tok)
    return out or raw_keywords


def _matches_any_synonym(haystack: str, synonym_phrases: list[str]) -> str | None:
    """Return the matched synonym phrase when ALL tokens of a learned synonym appear."""
    if not synonym_phrases:
        return None
    low = haystack.lower()
    for phrase in synonym_phrases:
        tokens = _normalize_keywords([phrase])
        if not tokens:
            continue
        if all(re.search(rf"\b{re.escape(t)}s?\b", low) for t in tokens):
            return phrase
    return None


_QUALIFIER_SPLIT_RE = re.compile(
    r"(?:\s+[-–—]\s+|\s*\(|\b(?:with|w/|to|for|from|on)\b)",
    re.IGNORECASE,
)


def _find_excluded_noun(
    clean_title: str,
    exclude_keywords: list[str],
    positive_keywords: list[str],
) -> str | None:
    """Check whether clean_title describes an excluded accessory/sister part.

    Respects English product-name grammar so genuine target items are never dropped just
    because they mention what component they connect to:
    - Ignores trailing qualifier clauses ('Hydraulic Hose - Deck Plate Cylinder',
      'Hydraulic Hose with Brass Fittings', 'Hydraulic Hose to Control Valve') once the
      prefix already matches the core positive keywords.
    - When the subject ALREADY contains all required positive keywords (e.g.
      'Used Center Cylinder Rod Hydraulic Hose', 'Wing Valve Hydraulic Hose',
      'Hydraulic Pump Hose'), only rejects an excluded noun if it appears AFTER the
      target noun as the actual head noun (e.g. 'Hydraulic Hose Flange',
      'Hydraulic Hose Clamp', 'Hydraulic Hose Guard', 'Hydraulic Hose Fitting').
    """
    if not clean_title or not exclude_keywords:
        return None

    pos_set = {k.lower() for k in positive_keywords}
    min_m = (
        max(1, min(len(positive_keywords), 2 if len(positive_keywords) >= 2 else 1))
        if positive_keywords
        else 0
    )

    subject = clean_title
    if positive_keywords:
        for delim in _QUALIFIER_SPLIT_RE.finditer(clean_title):
            prefix = clean_title[: delim.start()].strip(" -,;:|")
            if prefix:
                sc, _ = _keyword_match_score(prefix, positive_keywords)
                if sc >= min_m:
                    subject = prefix
                    break

    # Determine where the target entity head noun ends in `subject`.
    # If all required positive keywords match (e.g. 'Cylinder Rod Hydraulic Hose'), use the
    # last matched keyword; if the final target noun itself is present (e.g. 'hose' in
    # 'Lift Cylinder Hose' or 'Multi Coupler Hose'), use its end so modifiers BEFORE the head
    # noun aren't falsely hard-excluded (they flow cleanly to borderline AI verification).
    last_pos_end = -1
    if positive_keywords:
        subj_score, _ = _keyword_match_score(subject, positive_keywords)
        target_anchors = positive_keywords if subj_score >= min_m else [positive_keywords[-1]]
        for pk in target_anchors:
            for m in re.finditer(rf"\b{re.escape(pk)}[a-z0-9]*\b", subject, flags=re.IGNORECASE):
                if m.end() > last_pos_end:
                    last_pos_end = m.end()

    for raw_ex in exclude_keywords:
        ex = raw_ex.strip().lower()
        if len(ex) < 2 or ex in pos_set:
            continue
        pattern = rf"\b{re.escape(ex)}(?:s|es)?\b"
        for m in re.finditer(pattern, subject, flags=re.IGNORECASE):
            # If the title already names the target entity (e.g. 'Cylinder Rod Hydraulic Hose'
            # or 'Hydraulic Pump Hose'), an excluded noun BEFORE the target noun is just a
            # location/application modifier; only an excluded noun AFTER it ('Hose Flange',
            # 'Hose Clamp', 'Hose Fitting') changes what the product actually is!
            if last_pos_end >= 0 and m.start() < last_pos_end:
                continue
            return raw_ex
    return None


def evaluate_listing_with_blueprint(
    blueprint: SiteExtractionBlueprint,
    plan: ResearchPlan,
    snapshot: PageSnapshot,
    *,
    visited_canonicals: set[str] | None = None,
    trusted_category: bool = False,
) -> PageEvaluation | None:
    """Deterministically evaluate a listing/pagination page using learned site patterns,
    strict exclusions, synonyms, and a borderline queue for batched AI semantic verification.
    """
    keywords = _normalize_keywords(blueprint.relevance_keywords or plan.topic_keywords)
    if not keywords:
        return None

    # Only handle pages that actually look like listing/search/home pages
    if _is_likely_detail_page(snapshot, blueprint):
        return PageEvaluation(
            page_kind="detail",
            is_relevant=True,
            reason="Matched detail page shape via learned site blueprint.",
        )

    if not snapshot.candidate_links and not snapshot.pagination_controls:
        return None

    relevant_urls: list[str] = []
    skipped_links: list[SkippedLink] = []
    borderline_links: list[BorderlineCandidate] = []
    previews: list[ListingPreview] = []
    min_matches = max(1, min(len(keywords), 2 if len(keywords) >= 2 else 1))

    def _add_preview(link_href: str, link_text: str, link_snippet: str) -> None:
        preview_fields: dict[str, Any] = {}
        if link_text.strip():
            preview_fields["__title__"] = link_text.strip()
        price_match = _PRICE_RE.search(f"{link_text} {link_snippet}")
        if price_match:
            preview_fields["__price__"] = price_match.group(0)
        if preview_fields:
            previews.append(ListingPreview(url=link_href, fields=preview_fields))

    for link in snapshot.candidate_links:
        if not link.href:
            continue
        if link.section in ("sidebar", "footer", "nav"):
            skipped_links.append(
                SkippedLink(
                    url=link.href,
                    reason=f"Skipped {link.section} link to avoid unrelated recommendations.",
                )
            )
            continue
        if _url_matches_any(link.href, list(_EXCLUDE_PATH_HINTS) + blueprint.exclude_url_substrings):
            skipped_links.append(
                SkippedLink(url=link.href, reason="Skipped non-content navigation URL.")
            )
            continue

        clean_title = _strip_compatibility_clause(link.text.strip())

        # Layer 1: Strict exclusion of accessories / sister categories (0 AI calls)
        excluded_hit = _find_excluded_noun(
            clean_title, blueprint.exclude_keywords, keywords
        )
        if excluded_hit:
            skipped_links.append(
                SkippedLink(
                    url=link.href,
                    reason=f"Excluded non-matching category item ('{excluded_hit}') in '{link.text}'.",
                )
            )
            continue

        # Score primarily on the product's own title + URL so card boilerplate ('fits ...')
        # does not pull in unrelated accessories; include snippet only when title is tiny.
        if len(clean_title) >= 12:
            haystack = f"{clean_title} {link.href}"
        else:
            haystack = f"{clean_title} {_strip_compatibility_clause(link.snippet)} {link.href}"
        score, matched = _keyword_match_score(haystack, keywords)
        synonym_hit = (
            _matches_any_synonym(haystack, blueprint.synonym_phrases)
            if score < min_matches
            else None
        )

        # Layer 2: Clear positive match (exact keywords OR learned genuine synonym)
        if score >= min_matches or synonym_hit is not None:
            if link.href not in relevant_urls:
                relevant_urls.append(link.href)
            _add_preview(link.href, link.text, link.snippet)
            continue

        # Layer 3: Ambiguous / shortened-title items -> ALWAYS go through strict batched
        # semantic verification (never blindly auto-approved, even on category pages, so
        # unrelated promos/accessories like 'Tractor Seat Cushion' can never sneak in!).
        has_price = bool(_PRICE_RE.search(f"{link.text} {link.snippet}"))
        matches_detail_path = bool(
            blueprint.detail_url_substrings
            and _url_matches_any(link.href, blueprint.detail_url_substrings)
        )
        is_plausible_product = len(clean_title) >= 6 and (has_price or matches_detail_path)

        is_borderline = (
            (score >= 1 and len(clean_title) >= 6)
            or (trusted_category and is_plausible_product)
            or (len(keywords) == 1 and is_plausible_product)
        )
        if is_borderline:
            borderline_links.append(
                BorderlineCandidate(
                    url=link.href,
                    title=link.text.strip(),
                    snippet=link.snippet.strip(),
                    source_category=(
                        f"{snapshot.title} ({snapshot.url})" if trusted_category else None
                    ),
                )
            )
            _add_preview(link.href, link.text, link.snippet)
        else:
            skipped_links.append(
                SkippedLink(
                    url=link.href,
                    reason=f"Blueprint filter skipped '{link.text or link.href}' (matched {matched or ['none']}).",
                )
            )

    pagination_url, pagination_handle = pick_next_pagination_control(
        snapshot, visited_canonicals
    )

    # If zero relevant/borderline links and no pagination were found on a non-empty listing page,
    # return None so the orchestrator can optionally fall back to the LLM.
    if (
        not relevant_urls
        and not borderline_links
        and not pagination_url
        and not pagination_handle
        and snapshot.candidate_links
    ):
        return None

    return PageEvaluation(
        page_kind="listing",
        is_relevant=True,
        reason=(
            f"Blueprint evaluated listing page locally: queued {len(relevant_urls)} item(s), "
            f"flagged {len(borderline_links)} borderline, skipped {len(skipped_links)}."
        ),
        relevant_urls=relevant_urls,
        skipped_links=skipped_links,
        borderline_links=borderline_links,
        listing_previews=previews,
        pagination_url=pagination_url,
        pagination_handle=pagination_handle,
    )


def pick_next_pagination_control(
    snapshot: PageSnapshot,
    visited_canonicals: set[str] | None = None,
) -> tuple[str | None, str | None]:
    """
    Deterministically pick the next unvisited pagination URL or clickable button handle.
    Prefers explicit Next / Load More controls (skipping Previous/First), then falls back
    to the first unvisited numbered page link.
    """
    visited = visited_canonicals or set()
    visited_keys = {dedupe_url_key(u) for u in visited} | visited
    current_key = dedupe_url_key(snapshot.url)
    pagination_url: str | None = None
    pagination_handle: str | None = None

    # Pass 1: Prefer explicit "Next / › / » / Load More" controls (skipping Previous / ‹ / «)
    for pg in snapshot.pagination_controls:
        label = f"{pg.text} {pg.aria_label or ''}".strip().lower()
        if any(bad in label for bad in ("prev", "previous", "‹", "«", "first")):
            continue
        is_next = any(tok in label for tok in ("next", "more", "›", "»"))
        if is_next:
            if pg.href:
                cand_key = dedupe_url_key(pg.href, base_url=snapshot.url)
                if cand_key != current_key and cand_key not in visited_keys:
                    pagination_url = pg.href
                    break
                # If a "Next" link uses href="#" / same URL, treat it as a clickable JS handle
                if cand_key == current_key and pg.handle and pagination_handle is None:
                    pagination_handle = pg.handle
            elif pg.handle and pagination_handle is None:
                pagination_handle = pg.handle

    # Pass 2: If no explicit "Next" link matched, pick the first UNVISITED numbered page link
    if not pagination_url and not pagination_handle:
        for pg in snapshot.pagination_controls:
            label = f"{pg.text} {pg.aria_label or ''}".strip().lower()
            if any(bad in label for bad in ("prev", "previous", "‹", "«", "first")):
                continue
            if pg.href:
                cand_key = dedupe_url_key(pg.href, base_url=snapshot.url)
                if cand_key != current_key and cand_key not in visited_keys:
                    pagination_url = pg.href
                    break
            elif pg.handle and pagination_handle is None:
                pagination_handle = pg.handle

    return pagination_url, pagination_handle


def pick_backup_pagination_urls(
    snapshot: PageSnapshot,
    visited_canonicals: set[str] | None = None,
    *,
    primary_url: str | None = None,
    max_extra: int = 2,
) -> list[str]:
    """Return up to `max_extra` upcoming unvisited numbered pagination URLs as resilience anchors
    so a single broken page halfway through a 50-page crawl never snaps the pagination chain.
    """
    raw_visited = visited_canonicals or set()
    visited = {dedupe_url_key(u) for u in raw_visited} | set(raw_visited)
    visited.add(dedupe_url_key(snapshot.url))
    if primary_url:
        visited.add(dedupe_url_key(primary_url, base_url=snapshot.url))

    extras: list[str] = []
    for pg in snapshot.pagination_controls:
        if len(extras) >= max_extra:
            break
        if not pg.href:
            continue
        label = f"{pg.text} {pg.aria_label or ''}".strip().lower()
        if any(bad in label for bad in ("prev", "previous", "‹", "«", "first", "last")):
            continue
        # Only queue explicit numbered page links (e.g. '2', '3', 'Page 3') as backup anchors
        if not re.search(r"\b\d+\b", label):
            continue
        cand_key = dedupe_url_key(pg.href, base_url=snapshot.url)
        if cand_key not in visited:
            visited.add(cand_key)
            extras.append(pg.href)
    return extras


def _parse_page_kv_and_sections(
    snapshot: PageSnapshot, primary_body: str
) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    """Build normalized lookup maps for structured_blocks, inline Label: Value lines, and sections."""
    block_kv: dict[str, str] = {}
    for block in snapshot.structured_blocks:
        for k, v in block.items():
            ck = k.strip().lower()
            cv = v.strip()
            if ck and cv and ck not in block_kv:
                block_kv[ck] = cv

    text_kv: dict[str, str] = {}
    section_lines: dict[str, list[str]] = {}
    current_section: str | None = None

    for raw_line in primary_body.splitlines():
        line = re.sub(r"^[•\u2022\u25cf\-\*]+\s*", "", raw_line.strip()).strip()
        if not line:
            continue
        kv_match = re.match(r"^([A-Za-z][A-Za-z0-9 /\-()#.&]{1,48})\s*:\s*(.+)$", line)
        if kv_match:
            lbl = kv_match.group(1).strip().lower()
            val = kv_match.group(2).strip()
            if lbl not in text_kv:
                text_kv[lbl] = val
            current_section = None
            continue

        heading_match = re.match(r"^#{1,4}\s*(.+?)\s*$", line) or re.match(
            r"^([A-Za-z][A-Za-z0-9 /\-()#.&]{1,48})\s*:\s*$", line
        )
        if heading_match:
            current_section = heading_match.group(1).strip().lower()
            section_lines.setdefault(current_section, [])
            continue

        if current_section is not None:
            section_lines[current_section].append(line)

    sections_kv = {
        sec: "\n".join(lines) for sec, lines in section_lines.items() if lines
    }
    # Support two-line "Label :\nValue" specs (common on B2B/catalog pages like "Part No :\nFLR40936A")
    for sec, lines in section_lines.items():
        if len(lines) == 1 and len(lines[0]) <= 120 and sec not in text_kv:
            text_kv[sec] = lines[0]
    return block_kv, text_kv, sections_kv


def _extract_by_rule(
    rule: FieldExtractionRule,
    block_kv: dict[str, str],
    text_kv: dict[str, str],
    sections_kv: dict[str, str],
    primary_body: str,
    title: str,
) -> str | None:
    # 1. Exact structured_block keys learned by the blueprint (JSON-LD, <dl>, <table>)
    for bkey in rule.structured_block_keys:
        val = block_kv.get(bkey.strip().lower())
        if val:
            return val

    # 2. Learned text labels in structured_blocks, inline Label: Value, or multiline sections
    for lbl in rule.text_labels:
        norm = lbl.strip().lower()
        if rule.multiline_section and norm in sections_kv:
            return sections_kv[norm]
        if norm in block_kv:
            return block_kv[norm]
        if norm in text_kv:
            return text_kv[norm]
        if norm in sections_kv:
            return sections_kv[norm]

    # 3. Optional safe regex pattern learned by the blueprint
    if rule.regex_pattern:
        try:
            m = re.search(rule.regex_pattern, primary_body, flags=re.IGNORECASE)
            if m:
                val = m.group(1) if m.lastindex else m.group(0)
                if val and val.strip():
                    return val.strip()
        except re.error:
            pass

    # 4. Title rule for primary entity name
    if rule.from_title and title.strip():
        clean_title = re.split(r"\s+[\-|–|]\s+", title.strip())[0].strip()
        if clean_title:
            return clean_title

    return None


_ERROR_PAGE_TITLE_RE = re.compile(
    r"^\s*(?:internal server error|500\b|502\b|503\b|504\b|404\b|403\b|page not found|not found|bad gateway|service unavailable|access denied)\b",
    re.IGNORECASE,
)


def extract_record_with_blueprint(
    blueprint: SiteExtractionBlueprint,
    schema: DatasetSchema,
    snapshot: PageSnapshot,
    *,
    pre_verified: bool = False,
    semantically_approved: bool = False,
) -> tuple[ExtractionResult, float]:
    """
    Deterministically extract one record using the learned SiteExtractionBlueprint.

    Returns (ExtractionResult, coverage_ratio) where coverage_ratio is the fraction
    of non-URL schema columns populated. Never fabricates missing values.
    """
    if _ERROR_PAGE_TITLE_RE.match(snapshot.title or ""):
        return (
            ExtractionResult(
                is_relevant=False,
                reason=f"Skipped HTTP error page ('{snapshot.title}').",
                fields={},
            ),
            0.0,
        )

    primary_body = _strip_sidebar_recommendations(snapshot.main_text)
    clean_title = _strip_compatibility_clause(snapshot.title)
    keywords = _normalize_keywords(blueprint.relevance_keywords)

    # Layer 1: Reject hard-excluded primary nouns unless Gemini explicitly approved this item
    if not semantically_approved:
        excluded_hit = _find_excluded_noun(clean_title, blueprint.exclude_keywords, keywords)
        if excluded_hit:
            return (
                ExtractionResult(
                    is_relevant=False,
                    reason=(
                        f"Blueprint rejected '{snapshot.title}': excluded category word '{excluded_hit}'."
                    ),
                    fields={},
                ),
                0.0,
            )

    # Layer 2: Verify relevance unless already semantically approved by Gemini's strict verifier
    if keywords and not semantically_approved:
        min_matches = max(1, min(len(keywords), 2 if len(keywords) >= 2 else 1))
        combined_text = f"{clean_title}\n{primary_body}"
        title_score, title_matched = _keyword_match_score(clean_title, keywords)
        body_score, body_matched = _keyword_match_score(combined_text, keywords)
        synonym_hit = _matches_any_synonym(combined_text, blueprint.synonym_phrases)
        score = max(title_score, body_score)
        matched = title_matched if title_score >= body_score else body_matched
        if score < min_matches and synonym_hit is None:
            return (
                ExtractionResult(
                    is_relevant=False,
                    reason=(
                        f"Blueprint rejected '{snapshot.title}': insufficient topic match "
                        f"(matched {matched or ['none']})."
                    ),
                    fields={},
                ),
                0.0,
            )

    block_kv, text_kv, sections_kv = _parse_page_kv_and_sections(snapshot, primary_body)
    combined_kv = {**sections_kv, **text_kv, **block_kv}
    rule_map = {r.column_key: r for r in blueprint.field_rules}

    extracted: dict[str, Any] = {}
    non_url_total = 0
    non_url_filled = 0

    for idx, col in enumerate(schema.columns):
        col_low = col.key.lower()
        if any(tok in col_low for tok in ("image", "photo", "thumbnail", "picture")):
            extracted[col.key] = snapshot.image_url
            continue
        if col.key == "source_url" or col.type == "url":
            extracted[col.key] = snapshot.url
            continue

        non_url_total += 1
        rule = rule_map.get(col.key)
        val: str | None = None

        if rule is not None:
            val = _extract_by_rule(
                rule,
                block_kv,
                text_kv,
                sections_kv,
                primary_body,
                snapshot.title,
            )

        # Gentle token-overlap fallback across structured_blocks & parsed labels
        if val is None:
            val = _find_matching_kv(_column_match_tokens(col), combined_kv)

        # For broad catch-all detail/description/summary columns, aggregate structured specs
        # instead of leaving a tiny 1-word fragment like '1' or 'EPDM'.
        if (
            col_low in ("description", "summary", "details", "specifications", "specs")
            and (val is None or len(val.strip()) < 24)
        ):
            spec_lines: list[str] = []
            seen_k: set[str] = set()
            for k, v in {**text_kv, **block_kv}.items():
                if k not in seen_k and v and len(k) <= 45 and len(v) <= 220:
                    seen_k.add(k)
                    spec_lines.append(f"{k.title()}: {v}")
            if spec_lines:
                val = "\n".join(spec_lines[:15])

        # Primary name/title fallback if rule omitted from_title
        if val is None and idx == 0 and any(
            tok in col.key.lower() for tok in ("name", "title")
        ):
            clean_title = re.split(r"\s+[\-|–|]\s+", snapshot.title.strip())[0].strip()
            val = clean_title or None

        if val is None and col.type == "currency":
            pm = _PRICE_RE.search(primary_body)
            if pm:
                val = pm.group(0)

        extracted[col.key] = val  # Strictly None if unavailable — never fabricated!
        if val is not None:
            non_url_filled += 1

    coverage = (non_url_filled / non_url_total) if non_url_total > 0 else 1.0
    return (
        ExtractionResult(
            is_relevant=True,
            reason=f"Extracted locally via learned site blueprint ({non_url_filled}/{non_url_total} fields).",
            fields=extracted,
        ),
        coverage,
    )


def refine_blueprint_from_sample(
    blueprint: SiteExtractionBlueprint,
    schema: DatasetSchema,
    snapshot: PageSnapshot,
    verified_fields: dict[str, Any],
) -> SiteExtractionBlueprint:
    """Self-test the synthesized blueprint against Sample Page #1 and auto-patch missing rules.

    For any column Gemini extracted on Sample Page #1 that the initial blueprint missed
    (e.g., colon-less lines like 'Replaces ... OEM Number(s) 407441R1, ...'), automatically
    locate the exact structured_block key or line prefix in Sample Page #1 and attach a
    reusable rule so all 1,000+ subsequent pages extract that field accurately with 0 AI calls.
    """
    test_result, _ = extract_record_with_blueprint(
        blueprint, schema, snapshot, pre_verified=True
    )
    primary_body = _strip_sidebar_recommendations(snapshot.main_text)
    block_kv, _, _ = _parse_page_kv_and_sections(snapshot, primary_body)
    rule_map = {r.column_key: r for r in blueprint.field_rules}

    for col in schema.columns:
        if col.key == "source_url" or col.type == "url":
            continue
        expected_val = verified_fields.get(col.key)
        if expected_val is None:
            continue
        expected_str = (
            ", ".join(str(x) for x in expected_val)
            if isinstance(expected_val, list)
            else str(expected_val)
        ).strip()
        if not expected_str or len(expected_str) < 2:
            continue

        # Already extracted cleanly by current blueprint -> no patch needed
        got = test_result.fields.get(col.key)
        if got is not None and str(got).strip():
            continue

        rule = rule_map.get(col.key)
        if rule is None:
            rule = FieldExtractionRule(column_key=col.key)
            blueprint.field_rules.append(rule)
            rule_map[col.key] = rule

        # 1. Check if any structured_block holds this exact value
        exp_low = expected_str.lower()
        found_block_key: str | None = None
        for bkey, bval in block_kv.items():
            if exp_low in bval.lower() or bval.lower() in exp_low:
                found_block_key = bkey
                break
        if found_block_key and found_block_key not in rule.structured_block_keys:
            rule.structured_block_keys.append(found_block_key)
            continue

        # 2. Find the line in main_text containing the first significant snippet of expected_str
        probe = expected_str.split("\n")[0].split(",")[0].strip()
        if len(probe) < 2:
            continue
        for raw_line in primary_body.splitlines():
            clean_line = re.sub(r"^[•\u2022\u25cf\-\*]+\s*", "", raw_line.strip()).strip()
            pos = clean_line.lower().find(probe.lower())
            if pos > 2:
                prefix = clean_line[:pos].strip()
                if 2 <= len(prefix) <= 70:
                    if prefix.endswith(":"):
                        lbl = prefix[:-1].strip()
                        if lbl and lbl not in rule.text_labels:
                            rule.text_labels.append(lbl)
                    elif not rule.regex_pattern:
                        # Generalize stable prefix (e.g. 'Replaces ... OEM Number(s)') into safe regex
                        rule.regex_pattern = rf"{re.escape(prefix)}\s*([^\n]+)"
                    break

    return blueprint

