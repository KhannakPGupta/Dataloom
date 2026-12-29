"""Tests proving the Hybrid 'Learn Once, Extract 1,000s' Blueprint Engine & parallel /step-batch."""

from typing import Any

from fastapi.testclient import TestClient

from app.config import Settings
from app.engine.llm_client import (
    ExtractionResult,
    LLMClient,
    MockLLMClient,
    PageEvaluation,
    PlanAndSchemaOutput,
)
from app.main import create_app
from app.models.research import (
    DatasetSchema,
    FieldExtractionRule,
    PageSnapshot,
    ResearchPlan,
    SiteExtractionBlueprint,
)


class _CountingLLMClient(LLMClient):
    """Wraps MockLLMClient to count every single LLM invocation during a large crawl."""

    def __init__(self) -> None:
        self._inner = MockLLMClient()
        self.plan_calls = 0
        self.eval_calls = 0
        self.extract_calls = 0
        self.blueprint_calls = 0

    @property
    def provider_name(self):
        return "mock"

    @property
    def total_calls(self) -> int:
        return (
            self.plan_calls
            + self.eval_calls
            + self.extract_calls
            + self.blueprint_calls
        )

    def plan_research(
        self, objective: str, snapshot: PageSnapshot
    ) -> PlanAndSchemaOutput:
        self.plan_calls += 1
        return self._inner.plan_research(objective, snapshot)

    def evaluate_page(
        self, objective: str, plan: ResearchPlan, snapshot: PageSnapshot
    ) -> PageEvaluation:
        self.eval_calls += 1
        return self._inner.evaluate_page(objective, plan, snapshot)

    def extract_record(
        self, objective: str, schema: DatasetSchema, snapshot: PageSnapshot
    ) -> ExtractionResult:
        self.extract_calls += 1
        return self._inner.extract_record(objective, schema, snapshot)

    def synthesize_blueprint(
        self,
        objective: str,
        plan: ResearchPlan,
        schema: DatasetSchema,
        snapshot: PageSnapshot,
        sample_fields: dict[str, Any],
    ) -> SiteExtractionBlueprint:
        self.blueprint_calls += 1
        return self._inner.synthesize_blueprint(
            objective, plan, schema, snapshot, sample_fields
        )


def _build_large_catalog_pages(
    total_pages: int = 10, per_page: int = 20
) -> dict[str, dict[str, Any]]:
    """Simulate a 200-part agricultural parts catalog across 10 paginated pages."""
    pages: dict[str, dict[str, Any]] = {}
    domain = "parts-catalog.example"

    for p in range(1, total_pages + 1):
        list_url = f"https://{domain}/hydraulic-hoses?page={p}"
        links = []
        for idx in range(per_page):
            part_num = (p - 1) * per_page + idx + 1
            detail_url = f"https://{domain}/products/ag-hose-{part_num:04d}"
            price = f"${45 + (part_num % 90)}.99"
            links.append(
                {
                    "handle": f"lnk-{part_num}",
                    "text": f"Heavy Duty Agricultural Hose #{part_num:04d}",
                    "href": detail_url,
                    "snippet": f"{price} - Reinforced hydraulic agricultural hose",
                    "section": "main",
                }
            )
            # Detail page omits Price on odd items so listing-preview merge is verified too!
            structured_blocks = [
                {"Product Code": f"AGP-{part_num:04d}"},
                {"Diameter": f"{12 + (part_num % 4) * 6} mm"},
                {"Material": "EPDM Rubber" if part_num % 2 == 0 else "Braided PVC"},
                {"Pressure Rating": f"{2000 + (part_num % 5) * 500} PSI"},
            ]
            if part_num % 3 != 0:
                structured_blocks.append({"Length": f"{25 + (part_num % 4) * 25} ft"})

            pages[detail_url] = {
                "url": detail_url,
                "domain": domain,
                "title": f"Heavy Duty Agricultural Hose #{part_num:04d} | Parts Catalog",
                "page_hint": "detail",
                "structured_blocks": structured_blocks,
                "main_text": (
                    f"Heavy Duty Agricultural Hose #{part_num:04d}\n"
                    f"Product Code: AGP-{part_num:04d}\n"
                    f"Diameter: {12 + (part_num % 4) * 6} mm\n"
                    f"Material: {'EPDM Rubber' if part_num % 2 == 0 else 'Braided PVC'}\n"
                    f"Pressure Rating: {2000 + (part_num % 5) * 500} PSI\n"
                    + ("" if part_num % 2 == 1 else f"Price: {price}\n")
                ),
            }

        # Add an unrelated noise link on every listing page to verify filtering
        links.append(
            {
                "handle": f"noise-{p}",
                "text": f"Tractor Seat Cushion #{p}",
                "href": f"https://{domain}/products/seat-cushion-{p}",
                "snippet": "$89.00 - Foam seat pad",
                "section": "main",
            }
        )

        pagination = []
        if p < total_pages:
            pagination.append(
                {
                    "handle": f"pg-next-{p}",
                    "tag": "a",
                    "role": "pagination",
                    "text": "Next Page",
                    "href": f"https://{domain}/hydraulic-hoses?page={p + 1}",
                    "section": "main",
                }
            )

        pages[list_url] = {
            "url": list_url,
            "domain": domain,
            "title": f"Agricultural Hoses - Page {p}",
            "page_hint": "listing",
            "candidate_links": links,
            "pagination_controls": pagination,
        }

    return pages


def test_200_product_catalog_uses_at_most_4_llm_calls_with_parallel_batches() -> None:
    """Proves 210 pages (10 listings + 200 parts) extract with <= 4 LLM calls and 6x batching."""
    counter_llm = _CountingLLMClient()
    app = create_app(Settings(_env_file=None, llm_provider="mock"), llm_client=counter_llm)
    client = TestClient(app)

    pages = _build_large_catalog_pages(total_pages=10, per_page=20)
    start_url = "https://parts-catalog.example/hydraulic-hoses?page=1"

    plan_resp = client.post(
        "/api/v1/research/plan",
        json={
            "objective": (
                "Find all agricultural hoses on this website and collect product names, "
                "product codes, diameters, materials, pressure ratings, lengths, and prices."
            ),
            "initial_page": pages[start_url],
            "supports_batch": True,
            "batch_size": 6,
        },
    )
    assert plan_resp.status_code == 201
    task_id = plan_resp.json()["id"]

    step_data = client.post(f"/api/v1/research/{task_id}/start").json()
    batch_actions_seen = 0

    guard = 0
    while step_data["next_action"]["action_type"] not in ("finish", "pause_for_user"):
        guard += 1
        assert guard <= 80, "Batch loop took too many round-trips!"
        action = step_data["next_action"]

        if action["action_type"] == "batch_navigate":
            batch_actions_seen += 1
            batch_urls = action["batch_urls"]
            assert 2 <= len(batch_urls) <= 6
            resp = client.post(
                f"/api/v1/research/{task_id}/step-batch",
                json={"items": [{"page": pages[u]} for u in batch_urls]},
            )
            assert resp.status_code == 200
            step_data = resp.json()
        else:
            target = action["target_url"]
            resp = client.post(
                f"/api/v1/research/{task_id}/step",
                json={"page": pages[target]},
            )
            assert resp.status_code == 200
            step_data = resp.json()

    final_task = step_data["task"]
    assert final_task["status"] == "completed"
    assert len(final_task["records"]) == 200
    assert final_task["stats"]["pages_skipped"] >= 10  # All 10 seat cushions skipped!
    assert final_task["stats"]["blueprint_active"] is True
    assert final_task["stats"]["blueprint_hits"] >= 200
    assert batch_actions_seen >= 30  # Parallel 6x batches drove the whole catalog!

    # CRITICAL FREE-TIER PROOF: 210 pages crawled with ONLY 4 total LLM calls!
    assert counter_llm.total_calls <= 4
    assert final_task["stats"]["ai_calls_used"] == counter_llm.total_calls

    # Verify listing-preview merge + never fabricating missing Length on every 3rd part
    by_code = {r["data"]["product_code"]: r for r in final_task["records"]}
    assert len(by_code) == 200
    assert by_code["AGP-0001"]["data"]["price"] == "$46.99"  # Merged from listing!
    assert by_code["AGP-0003"]["data"]["length"] is None  # Missing -> stays None!
    assert "Length" in by_code["AGP-0003"]["missing_fields"]


def test_blueprint_outlier_page_falls_back_to_llm_cleanly() -> None:
    """When a rare page has an unexpected layout yielding 0 blueprint fields, fall back to LLM."""
    counter_llm = _CountingLLMClient()

    class _OutlierFallbackLLM(_CountingLLMClient):
        def synthesize_blueprint(
            self, objective, plan, schema, snapshot, sample_fields
        ) -> SiteExtractionBlueprint:
            self.blueprint_calls += 1
            # Return an intentionally narrow rule that won't match the outlier page's prose
            return SiteExtractionBlueprint(
                domain=snapshot.domain,
                relevance_keywords=["hose"],
                field_rules=[
                    FieldExtractionRule(
                        column_key="product_code",
                        structured_block_keys=["ExactWeirdKey"],
                        text_labels=["ExactWeirdLabel"],
                    )
                ],
                learned_from_urls=[snapshot.url],
            )

        def extract_record(
            self, objective: str, schema: DatasetSchema, snapshot: PageSnapshot
        ) -> ExtractionResult:
            self.extract_calls += 1
            if "outlier" in snapshot.url:
                return ExtractionResult(
                    is_relevant=True,
                    reason="LLM rescued outlier layout.",
                    fields={"product_code": "OUTLIER-999", "source_url": snapshot.url},
                )
            return self._inner.extract_record(objective, schema, snapshot)

    llm = _OutlierFallbackLLM()
    client = TestClient(create_app(Settings(_env_file=None, llm_provider="mock"), llm_client=llm))

    plan = client.post(
        "/api/v1/research/plan",
        json={
            "objective": "Find all agricultural hoses and collect product codes.",
            "initial_page": {
                "url": "https://shop.example/hoses",
                "domain": "shop.example",
                "title": "Hoses",
                "page_hint": "listing",
                "candidate_links": [
                    {
                        "handle": "l1",
                        "text": "Standard Agricultural Hose",
                        "href": "https://shop.example/products/std-1",
                        "snippet": "Agricultural hose",
                        "section": "main",
                    },
                    {
                        "handle": "l2",
                        "text": "Special Agricultural Hose Outlier",
                        "href": "https://shop.example/products/outlier-2",
                        "snippet": "Agricultural hose",
                        "section": "main",
                    },
                ],
            },
        },
    ).json()
    task_id = plan["id"]

    # Start -> navigates to std-1
    client.post(f"/api/v1/research/{task_id}/start")
    # Page 1: learns blueprint
    client.post(
        f"/api/v1/research/{task_id}/step",
        json={
            "page": {
                "url": "https://shop.example/products/std-1",
                "domain": "shop.example",
                "title": "Standard Agricultural Hose",
                "page_hint": "detail",
                "main_text": "Standard Agricultural Hose\nProduct Code: STD-001",
            }
        },
    )
    assert llm.blueprint_calls == 1
    assert llm.extract_calls == 1

    # Page 2: rich prose (>250 chars) with NO matching labels/title -> triggers LLM outlier fallback!
    res = client.post(
        f"/api/v1/research/{task_id}/step",
        json={
            "page": {
                "url": "https://shop.example/products/outlier-2",
                "domain": "shop.example",
                "title": "",
                "page_hint": "detail",
                "main_text": (
                    "This special agricultural hose is designed for high-flow irrigation lines "
                    "across steep terrain and rugged farm equipment installations. Built with "
                    "multi-layer synthetic elastomers tested under extreme heat and field stress "
                    "for commercial growers across North America. Item reference OUTLIER-999."
                ),
            }
        },
    ).json()

    assert llm.extract_calls == 2  # Outlier page cleanly fell back to LLM!
    codes = {r["data"].get("product_code") for r in res["task"]["records"]}
    assert "OUTLIER-999" in codes


def test_queued_detail_pages_with_review_pagers_extract_records_instead_of_listing_skip() -> None:
    """Regression test for real e-commerce product pages (e.g. partsasap.com) that have
    review pagers / many links so page_hint arrives as 'listing' — must still extract every record!
    """
    counter_llm = _CountingLLMClient()
    app = create_app(Settings(_env_file=None, llm_provider="mock"), llm_client=counter_llm)
    client = TestClient(app)

    domain = "partsasap.example"
    start_url = f"https://{domain}/catalogsearch/result/?q=hydraulic+hose"

    product_links = [
        {
            "handle": f"h-{i}",
            "text": f"Hydraulic Hose {i * 12}in x 1/2in NPT",
            "href": f"https://{domain}/hydraulic-hose-{i}.html",
            "snippet": f"${25 + i}.99 - Hydraulic Hose",
            "section": "main",
        }
        for i in range(1, 16)
    ]

    # Every product detail page intentionally mimics Magento: page_hint="listing" + review pager + 20 links!
    detail_pages = {
        f"https://{domain}/hydraulic-hose-{i}.html": {
            "url": f"https://{domain}/hydraulic-hose-{i}.html",
            "domain": domain,
            "title": f"Hydraulic Hose {i * 12}in x 1/2in NPT | PartsASAP",
            "page_hint": "listing",  # Mimics misclassified Magento product page!
            "pagination_controls": [
                {"handle": "rev-next", "text": "Next", "href": f"https://{domain}/hydraulic-hose-{i}.html#reviews", "section": "main"}
            ],
            "candidate_links": [
                {"handle": f"rel-{j}", "text": f"Unrelated Tractor Part {j}", "href": f"https://{domain}/part-{j}.html", "section": "main"}
                for j in range(20)
            ],
            "structured_blocks": [
                {"ASAP Item No.#": f"1182{i:02d}"},
                {"Hose": "1/2\""},
                {"PSI": "4000"},
                {"Overall Length": f"{i * 12}\""},
            ],
            "main_text": (
                f"Hydraulic Hose {i * 12}in x 1/2in NPT\n"
                f"ASAP Item No.#: 1182{i:02d}\n"
                f"Price: ${25 + i}.99\n"
                f"• Hose: 1/2\"\n"
                f"• PSI: 4000\n"
                f"• Overall Length: {i * 12}\"\n"
            ),
        }
        for i in range(1, 16)
    }

    plan = client.post(
        "/api/v1/research/plan",
        json={
            "objective": "Find all hydraulic hoses and collect product names, ASAP item numbers, PSI, overall length, and prices.",
            "initial_page": {
                "url": start_url,
                "domain": domain,
                "title": "Search results for hydraulic hose",
                "page_hint": "listing",
                "candidate_links": product_links,
            },
            "supports_batch": True,
            "batch_size": 6,
        },
    ).json()
    task_id = plan["id"]

    step_data = client.post(f"/api/v1/research/{task_id}/start").json()
    while step_data["next_action"]["action_type"] not in ("finish", "pause_for_user"):
        action = step_data["next_action"]
        if action["action_type"] == "batch_navigate":
            step_data = client.post(
                f"/api/v1/research/{task_id}/step-batch",
                json={"items": [{"page": detail_pages[u]} for u in action["batch_urls"]]},
            ).json()
        else:
            step_data = client.post(
                f"/api/v1/research/{task_id}/step",
                json={"page": detail_pages[action["target_url"]]},
            ).json()

    final_task = step_data["task"]
    assert final_task["status"] == "completed"
    # ALL 15 hydraulic hoses extracted (NOT 1 record + 300 skipped links!)
    assert len(final_task["records"]) == 15
    assert final_task["stats"]["pages_skipped"] == 0
    assert counter_llm.total_calls <= 4


def test_entity_key_does_not_collapse_columns_containing_id_substring() -> None:
    """Columns like 'inside_diameter', 'width', 'fluid' must NOT trigger 'id' code deduplication."""
    from app.engine.normalizer import build_entity_key
    from app.models.research import ColumnSchema

    schema = DatasetSchema(
        dataset_name="Hoses",
        columns=[
            ColumnSchema(key="product_name", label="Product Name", type="text"),
            ColumnSchema(key="inside_diameter", label="Inside Diameter", type="text"),
            ColumnSchema(key="fluid", label="Fluid", type="text"),
            ColumnSchema(key="source_url", label="Source URL", type="url"),
        ],
    )
    k1 = build_entity_key(
        {"product_name": "Hose 96in", "inside_diameter": "1/2\"", "fluid": "Hydraulic Oil"},
        schema,
        "https://shop.example/hose-96",
    )
    k2 = build_entity_key(
        {"product_name": "Hose 60in", "inside_diameter": "1/2\"", "fluid": "Hydraulic Oil"},
        schema,
        "https://shop.example/hose-60",
    )
    assert k1 != k2
    assert k1 == "name:hose-96in"
    assert k2 == "name:hose-60in"


def test_blueprint_pagination_skips_previous_and_visited_page_1() -> None:
    """On Page 2 with Previous/Page 1/Page 2/Page 3/Next controls, must advance to Page 3."""
    from app.engine.blueprint import evaluate_listing_with_blueprint
    from app.models.research import InteractiveElement

    bp = SiteExtractionBlueprint(
        domain="parts.example",
        relevance_keywords=["hydraulic", "hose"],
        detail_url_substrings=["/products/"],
    )
    plan = ResearchPlan(
        objective_summary="Find hydraulic hoses",
        target_entity="hydraulic hoses",
        topic_keywords=["hydraulic", "hose"],
    )
    snap = PageSnapshot(
        url="https://parts.example/hoses?page=2",
        domain="parts.example",
        title="Hydraulic Hoses - Page 2",
        page_hint="listing",
        candidate_links=[
            InteractiveElement(
                handle="l1",
                text="Hydraulic Hose 84in",
                href="https://parts.example/products/hose-84",
                section="main",
            )
        ],
        pagination_controls=[
            InteractiveElement(
                handle="p-prev",
                role="pagination",
                text="Previous",
                href="https://parts.example/hoses?page=1",
                section="main",
            ),
            InteractiveElement(
                handle="p-1",
                role="pagination",
                text="1",
                href="https://parts.example/hoses?page=1",
                section="main",
            ),
            InteractiveElement(
                handle="p-2",
                role="pagination",
                text="2",
                href="https://parts.example/hoses?page=2",
                section="main",
            ),
            InteractiveElement(
                handle="p-3",
                role="pagination",
                text="3",
                href="https://parts.example/hoses?page=3",
                section="main",
            ),
            InteractiveElement(
                handle="p-next",
                role="pagination",
                text="Next",
                href="https://parts.example/hoses?page=3",
                section="main",
            ),
        ],
    )

    ev = evaluate_listing_with_blueprint(
        bp,
        plan,
        snap,
        visited_canonicals={"https://parts.example/hoses?page=1", "https://parts.example/hoses?page=2"},
    )
    assert ev is not None
    assert ev.pagination_url == "https://parts.example/hoses?page=3"


def test_self_validating_blueprint_learns_colonless_oem_line_automatically() -> None:
    """Blueprint self-refinement learns colon-less prefixes (like OEM replacement lines) automatically."""
    from app.engine.blueprint import (
        extract_record_with_blueprint,
        refine_blueprint_from_sample,
    )
    from app.models.research import ColumnSchema

    schema = DatasetSchema(
        dataset_name="Hoses",
        columns=[
            ColumnSchema(key="product_name", label="Product Name", type="text"),
            ColumnSchema(key="oem_numbers", label="OEM Replacement Numbers", type="text"),
            ColumnSchema(key="source_url", label="Source URL", type="url"),
        ],
    )
    sample_page = PageSnapshot(
        url="https://parts.example/hose-1",
        domain="parts.example",
        title="Hydraulic Hose 96in",
        page_hint="detail",
        main_text=(
            "Hydraulic Hose 96in\n"
            "• Replaces Hydraulic Hose and Couplings OEM Number(s) 407441R1, 45A596, H412M96\n"
            "• PSI: 4000\n"
        ),
    )
    # Initial weak blueprint missed oem_numbers rule completely
    weak_bp = SiteExtractionBlueprint(
        domain="parts.example",
        relevance_keywords=["hydraulic", "hose"],
        field_rules=[FieldExtractionRule(column_key="product_name", from_title=True)],
    )
    refined = refine_blueprint_from_sample(
        weak_bp,
        schema,
        sample_page,
        verified_fields={
            "product_name": "Hydraulic Hose 96in",
            "oem_numbers": "407441R1, 45A596, H412M96",
        },
    )

    # Now test refined blueprint on a BRAND-NEW page #2 with 0 LLM calls!
    page_2 = PageSnapshot(
        url="https://parts.example/hose-2",
        domain="parts.example",
        title="Hydraulic Hose 60in",
        page_hint="detail",
        main_text=(
            "Hydraulic Hose 60in\n"
            "• Replaces Hydraulic Hose and Couplings OEM Number(s) 407438R1, 82C60, TY3011\n"
            "• PSI: 4000\n"
        ),
    )
    res, coverage = extract_record_with_blueprint(refined, schema, page_2, pre_verified=True)
    assert res.is_relevant is True
    assert res.fields["oem_numbers"] == "407438R1, 82C60, TY3011"
    assert coverage == 1.0


def test_blueprint_matches_reordered_multiword_keywords_on_page_2() -> None:
    """Multi-word keywords like 'hydraulic hose' must still match 'Hose, Hydraulic 1/2in' on Page 2+."""
    from app.engine.blueprint import evaluate_listing_with_blueprint
    from app.models.research import InteractiveElement

    bp = SiteExtractionBlueprint(
        domain="partsasap.example",
        relevance_keywords=["hydraulic hose"],
    )
    plan = ResearchPlan(
        objective_summary="Find hydraulic hoses",
        target_entity="hydraulic hoses",
        topic_keywords=["hydraulic hose"],
    )
    snap = PageSnapshot(
        url="https://partsasap.example/catalogsearch/result/?p=2&q=hydraulic+hose",
        domain="partsasap.example",
        title="Search Results Page 2",
        page_hint="listing",
        candidate_links=[
            InteractiveElement(
                handle="l1",
                text="Hose, Hydraulic 1/2\" x 96\" NPT",
                href="https://partsasap.example/hose-hydraulic-96.html",
                snippet="$38.99",
                section="main",
            )
        ],
        pagination_controls=[
            InteractiveElement(
                handle="p-next",
                role="pagination",
                text="Page Next",
                aria_label="Next",
                href="https://partsasap.example/catalogsearch/result/?p=3&q=hydraulic+hose",
                section="main",
            )
        ],
    )
    ev = evaluate_listing_with_blueprint(
        bp,
        plan,
        snap,
        visited_canonicals={"https://partsasap.example/catalogsearch/result?p=2&q=hydraulic+hose"},
    )
    assert ev is not None
    assert ev.relevant_urls == ["https://partsasap.example/hose-hydraulic-96.html"]
    assert ev.pagination_url == "https://partsasap.example/catalogsearch/result/?p=3&q=hydraulic+hose"


def test_orchestrator_recovers_pagination_when_llm_omits_it_and_uses_live_tab() -> None:
    """Even if Gemini omits pagination_url on Page 1, orchestrator must recover Page 2 from
    snapshot.pagination_controls and navigate Page 2 with prefer_live_tab=True (not batched).
    """

    class _ForgetfulPaginationLLM(MockLLMClient):
        def evaluate_page(self, objective, plan, snapshot):
            ev = super().evaluate_page(objective, plan, snapshot)
            # Simulate an LLM forgetting the optional pagination_url on Page 1!
            ev.pagination_url = None
            ev.pagination_handle = None
            return ev

    app = create_app(Settings(_env_file=None, llm_provider="mock"), llm_client=_ForgetfulPaginationLLM())
    client = TestClient(app)
    domain = "partsasap.example"
    page1_url = f"https://{domain}/catalogsearch/result/?q=hydraulic+hose"
    page2_url = f"https://{domain}/catalogsearch/result/?p=2&q=hydraulic+hose"

    plan = client.post(
        "/api/v1/research/plan",
        json={
            "objective": "Find all hydraulic hoses and collect product names and prices.",
            "initial_page": {
                "url": page1_url,
                "domain": domain,
                "title": "Search Results Page 1",
                "page_hint": "listing",
                "candidate_links": [
                    {
                        "handle": "p1-1",
                        "text": "Hydraulic Hose 96in x 1/2in",
                        "href": f"https://{domain}/hydraulic-hose-1.html",
                        "snippet": "$38.99",
                        "section": "main",
                    },
                    {
                        "handle": "p1-2",
                        "text": "Hydraulic Hose 84in x 3/8in",
                        "href": f"https://{domain}/hydraulic-hose-2.html",
                        "snippet": "$30.99",
                        "section": "main",
                    },
                ],
                "pagination_controls": [
                    {
                        "handle": "pg-next",
                        "role": "pagination",
                        "text": "Next",
                        "href": page2_url,
                        "section": "main",
                    }
                ],
            },
            "supports_batch": True,
            "batch_size": 6,
        },
    ).json()
    task_id = plan["id"]

    # Step 1: start -> navigates to detail #1
    s1 = client.post(f"/api/v1/research/{task_id}/start").json()
    assert s1["next_action"]["action_type"] == "navigate"
    assert s1["next_action"]["target_url"] == f"https://{domain}/hydraulic-hose-1.html"
    assert s1["next_action"]["prefer_live_tab"] is False

    # Step 2: submit detail #1 -> learns blueprint -> next batch includes BOTH detail #2
    # AND Page 2 in parallel, with Page 2 tagged in listing_urls so SSR sites fetch it in
    # ~150ms while JS SPAs auto-fallback to the live tab!
    s2 = client.post(
        f"/api/v1/research/{task_id}/step",
        json={
            "page": {
                "url": f"https://{domain}/hydraulic-hose-1.html",
                "domain": domain,
                "title": "Hydraulic Hose 96in x 1/2in",
                "page_hint": "detail",
                "main_text": "Hydraulic Hose 96in x 1/2in\nPrice: $38.99",
            }
        },
    ).json()
    assert s2["next_action"]["action_type"] == "batch_navigate"
    assert f"https://{domain}/hydraulic-hose-2.html" in s2["next_action"]["batch_urls"]
    assert any("p=2" in u for u in s2["next_action"]["batch_urls"])
    assert len(s2["next_action"]["listing_urls"]) == 1
    assert "p=2" in s2["next_action"]["listing_urls"][0]


def test_blueprint_strict_accuracy_rejects_tubes_and_fits_couplers() -> None:
    """Strict accuracy check: 'Used Self-Leveling Hydraulic Tube' and 'Quick Coupler fits
    Hydraulic Hose and Couplings' must NOT sneak in when researching 'hydraulic hoses',
    while genuine hydraulic hoses must be kept deterministically.
    """
    from app.engine.blueprint import evaluate_listing_with_blueprint
    from app.models.research import InteractiveElement

    bp = SiteExtractionBlueprint(
        domain="partsasap.example",
        detail_url_substrings=["/products/"],
        relevance_keywords=["hydraulic", "hose"],
    )
    plan = ResearchPlan(
        objective_summary="Find hydraulic hoses",
        target_entity="hydraulic hoses",
        topic_keywords=["hydraulic", "hose"],
    )
    snap = PageSnapshot(
        url="https://partsasap.example/catalogsearch/result/?p=65&q=hydraulic+hose",
        domain="partsasap.example",
        title="Search Results Page 65",
        page_hint="listing",
        candidate_links=[
            InteractiveElement(
                handle="l1",
                text='Hydraulic Hose 96" x 1/2" with 1/2" NPT Rigid Male Ends fits Hydraulic Hose and Couplings 407441R1',
                href="https://partsasap.example/products/hydraulic-hose-96",
                snippet="$38.99",
                section="main",
            ),
            InteractiveElement(
                handle="l2",
                text="Used Self-Leveling Hydraulic Tube to Bucket Tip Link",
                href="https://partsasap.example/products/used-hydraulic-tube-466194",
                snippet="$49.00",
                section="main",
            ),
            InteractiveElement(
                handle="l3",
                text='1/2" Male Quick Coupler fits Hydraulic Hose and Couplings',
                href="https://partsasap.example/products/quick-coupler-12",
                snippet="fits Hydraulic Hose and Couplings $14.99",
                section="main",
            ),
            InteractiveElement(
                handle="l4",
                text="2500 PSI Hydraulic Tie Rod Cylinder",
                href="https://partsasap.example/products/hydraulic-cylinder-2500",
                snippet="$129.00",
                section="main",
            ),
        ],
    )

    ev = evaluate_listing_with_blueprint(bp, plan, snap, visited_canonicals=set())
    assert ev is not None
    assert ev.relevant_urls == ["https://partsasap.example/products/hydraulic-hose-96"]
    assert len(ev.skipped_links) == 1  # quick coupler (0 matches)
    assert len(ev.borderline_links) == 2  # tube & cylinder flagged borderline only when exclude_keywords is empty


def test_semantic_layer_keeps_synonyms_and_borderline_while_blocking_accessories() -> None:
    """Verify 3-layer accuracy:
    - Keeps exact matches (even 'Hydraulic Hose ... with Brass Fittings')
    - Keeps learned synonyms ('2-Wire Hose Assembly') with 0 AI calls
    - Strictly rejects accessories ('Hydraulic Hose Clamp', 'Hydraulic Hose Reel', 'Hydraulic Tube', 'Quick Coupler')
    - Verifies borderline items ('Hydraulic Flex Line 4000 PSI' vs 'Hydraulic Steering Valve') in one AI batch
    """
    from app.engine.blueprint import evaluate_listing_with_blueprint
    from app.models.research import InteractiveElement

    bp = SiteExtractionBlueprint(
        domain="partsasap.example",
        detail_url_substrings=["/products/"],
        relevance_keywords=["hydraulic", "hose"],
        synonym_phrases=["hose assembly", "flex hose"],
        exclude_keywords=["tube", "coupler", "coupling", "clamp", "reel", "fitting", "cylinder"],
    )
    plan = ResearchPlan(
        objective_summary="Find all hydraulic hoses",
        target_entity="hydraulic hoses",
        topic_keywords=["hydraulic", "hose"],
    )
    snap = PageSnapshot(
        url="https://partsasap.example/catalogsearch/result/?p=2&q=hydraulic+hose",
        domain="partsasap.example",
        title="Search Results Page 2",
        page_hint="listing",
        candidate_links=[
            # 1. Exact match WITH excluded word after 'with' -> MUST KEEP
            InteractiveElement(
                handle="l1",
                text='Hydraulic Hose 96" x 1/2" with Brass Fittings',
                href="https://partsasap.example/products/hose-96",
                snippet="$38.99",
                section="main",
            ),
            # 2. Learned synonym (missing word 'hydraulic') -> MUST KEEP locally
            InteractiveElement(
                handle="l2",
                text='1/2" x 48" 2-Wire Hose Assembly 4000 PSI',
                href="https://partsasap.example/products/hose-assembly-48",
                snippet="$27.50",
                section="main",
            ),
            # 3. Accessory containing BOTH 'hydraulic' and 'hose' -> MUST REJECT strictly!
            InteractiveElement(
                handle="l3",
                text='Hydraulic Hose Clamp 1/2" Heavy Duty',
                href="https://partsasap.example/products/hose-clamp-12",
                snippet="$4.99",
                section="main",
            ),
            # 4. Reel containing BOTH 'hydraulic' and 'hose' -> MUST REJECT strictly!
            InteractiveElement(
                handle="l4",
                text="Hydraulic Hose Reel 50ft Retractable",
                href="https://partsasap.example/products/hose-reel-50",
                snippet="$249.00",
                section="main",
            ),
            # 5. Tube -> MUST REJECT strictly!
            InteractiveElement(
                handle="l5",
                text="Used Self-Leveling Hydraulic Tube to Bucket Tip Link",
                href="https://partsasap.example/products/hydraulic-tube-466194",
                snippet="$49.00",
                section="main",
            ),
            # 6. Ambiguous / renamed real hose (no 'hose' word, not excluded) -> BORDERLINE for AI!
            InteractiveElement(
                handle="l6",
                text='1/2" x 72" High-Pressure Hydraulic Flex Line 4000 PSI',
                href="https://partsasap.example/products/flex-line-72",
                snippet="$34.00",
                section="main",
            ),
        ],
    )

    ev = evaluate_listing_with_blueprint(bp, plan, snap, visited_canonicals=set())
    assert ev is not None
    assert ev.relevant_urls == [
        "https://partsasap.example/products/hose-96",
        "https://partsasap.example/products/hose-assembly-48",
    ]
    # Borderline holds ONLY the ambiguous non-excluded flex line (clamp/reel/tube were strictly rejected!)
    assert [b.url for b in ev.borderline_links] == [
        "https://partsasap.example/products/flex-line-72"
    ]
    assert len(ev.skipped_links) == 3


def test_orchestrator_flushes_borderline_items_through_semantic_verifier() -> None:
    """End-to-end: orchestrator batches ambiguous titles to classify_borderline_links,
    extracts only the strictly approved item, and skips rejected borderline items!
    """

    class _SemanticMockLLM(MockLLMClient):
        def __init__(self) -> None:
            self.borderline_batches = 0

        def synthesize_blueprint(self, objective, plan, schema, snapshot, sample_fields):
            bp = super().synthesize_blueprint(objective, plan, schema, snapshot, sample_fields)
            bp.relevance_keywords = ["hydraulic", "hose"]
            bp.exclude_keywords = ["tube", "coupler", "clamp", "reel"]
            return bp

        def classify_borderline_links(self, objective, plan, candidates):
            self.borderline_batches += 1
            # Strictly approve only the genuine flex line, reject the steering unit
            return [c.url for c in candidates if "flex line" in c.title.lower()]

    llm = _SemanticMockLLM()
    app = create_app(Settings(_env_file=None, llm_provider="mock"), llm_client=llm)
    client = TestClient(app)
    domain = "partsasap.example"

    plan = client.post(
        "/api/v1/research/plan",
        json={
            "objective": "Find all hydraulic hoses and collect product names and prices.",
            "initial_page": {
                "url": f"https://{domain}/catalogsearch/result/?q=hydraulic+hose",
                "domain": domain,
                "title": "Search Results Page 1",
                "page_hint": "listing",
                "candidate_links": [
                    {
                        "handle": "p1",
                        "text": 'Hydraulic Hose 96" x 1/2"',
                        "href": f"https://{domain}/products/hose-1",
                        "snippet": "$38.99",
                        "section": "main",
                    }
                ],
                "pagination_controls": [
                    {
                        "handle": "pg2",
                        "role": "pagination",
                        "text": "Next",
                        "href": f"https://{domain}/catalogsearch/result/?p=2&q=hydraulic+hose",
                        "section": "main",
                    }
                ],
            },
            "supports_batch": True,
            "batch_size": 12,
        },
    ).json()
    task_id = plan["id"]

    pages = {
        f"https://{domain}/products/hose-1": {
            "url": f"https://{domain}/products/hose-1",
            "domain": domain,
            "title": 'Hydraulic Hose 96" x 1/2"',
            "page_hint": "detail",
            "main_text": 'Hydraulic Hose 96" x 1/2"\nPrice: $38.99',
        },
        f"https://{domain}/catalogsearch/result?p=2&q=hydraulic+hose": {
            "url": f"https://{domain}/catalogsearch/result?p=2&q=hydraulic+hose",
            "domain": domain,
            "title": "Search Results Page 2",
            "page_hint": "listing",
            "candidate_links": [
                {
                    "handle": "b1",
                    "text": '1/2" x 72" High-Pressure Hydraulic Flex Line 4000 PSI',
                    "href": f"https://{domain}/products/flex-line-72",
                    "snippet": "$34.00",
                    "section": "main",
                },
                {
                    "handle": "b2",
                    "text": "Hydraulic Steering Orbitrol Unit",
                    "href": f"https://{domain}/products/steering-unit",
                    "snippet": "$210.00",
                    "section": "main",
                },
                {
                    "handle": "x1",
                    "text": "Hydraulic Hose Clamp 1/2\"",
                    "href": f"https://{domain}/products/hose-clamp",
                    "snippet": "$4.99",
                    "section": "main",
                },
            ],
        },
        f"https://{domain}/products/flex-line-72": {
            "url": f"https://{domain}/products/flex-line-72",
            "domain": domain,
            "title": '1/2" x 72" High-Pressure Hydraulic Flex Line 4000 PSI',
            "page_hint": "detail",
            "main_text": '1/2" x 72" High-Pressure Hydraulic Flex Line 4000 PSI\nPrice: $34.00',
        },
    }

    step = client.post(f"/api/v1/research/{task_id}/start").json()
    while step["next_action"]["action_type"] not in ("finish", "pause_for_user"):
        act = step["next_action"]
        if act["action_type"] == "batch_navigate":
            items = [{"page": pages[u]} for u in act["batch_urls"]]
            step = client.post(f"/api/v1/research/{task_id}/step-batch", json={"items": items}).json()
        else:
            step = client.post(f"/api/v1/research/{task_id}/step", json={"page": pages[act["target_url"]]}).json()

    assert llm.borderline_batches == 1
    names = [r["data"]["product_name"] for r in step["task"]["records"]]
    assert 'Hydraulic Hose 96" x 1/2"' in names
    assert '1/2" x 72" High-Pressure Hydraulic Flex Line 4000 PSI' in names
    assert len(names) == 2  # Steering unit & clamp strictly excluded!


def test_starting_on_high_pagination_page_automatically_resets_to_page_1() -> None:
    """If the user launches a new scan while still on Page 65 (?p=65&q=...) from an earlier
    crawl, start_task must jump to Page 1 instead of scanning the empty tail end for 0 records.
    """
    app = create_app(Settings(_env_file=None, llm_provider="mock"))
    client = TestClient(app)

    plan = client.post(
        "/api/v1/research/plan",
        json={
            "objective": "Find all hydraulic hoses and collect product names and prices.",
            "initial_page": {
                "url": "https://www.partsasap.com/catalogsearch/result/index?p=65&q=hydraulic+hose",
                "domain": "partsasap.com",
                "title": "Search results for: 'hydraulic hose'",
                "page_hint": "listing",
                "candidate_links": [
                    {
                        "handle": "b1",
                        "text": "Rusty Steel Bushing",
                        "href": "https://www.partsasap.com/bushing-999.html",
                        "snippet": "$9.99",
                        "section": "main",
                    }
                ],
            },
            "supports_batch": True,
            "batch_size": 12,
        },
    ).json()

    started = client.post(f"/api/v1/research/{plan['id']}/start").json()
    act = started["next_action"]
    assert act["action_type"] == "navigate"
    assert act["prefer_live_tab"] is True
    assert act["target_url"] == "https://www.partsasap.com/catalogsearch/result/index?q=hydraulic+hose"


def test_category_urls_navigate_as_live_listing_and_handle_compound_and_twoline_specs() -> None:
    """Universal B2B catalog regression test (e.g. durgaengineers.in):
    - Homepage category links (/category/turbo-intercooler) are queued as LISTING pages with prefer_live_tab=True (NOT detail!)
    - Generic container nouns ('components', 'details', 'images') are stripped from keywords
    - Compound/hyphenated keywords match ('turbo' -> 'Turbocharger', 'intercooler' -> 'Inter Cooler')
    - Two-line 'Part No :\\nFLR40936A' specs extract cleanly via blueprint
    """
    from app.engine.blueprint import _normalize_keywords, extract_record_with_blueprint
    from app.engine.llm_client import PageEvaluation, _keyword_match_score
    from app.models.research import ColumnSchema, FieldExtractionRule

    # 1. Generic nouns stripped + compound matching works
    kws = _normalize_keywords(["turbo", "intercooler", "components", "details", "images"])
    assert kws == ["turbo", "intercooler"]
    sc1, _ = _keyword_match_score('Turbocharger Oil Inlet Flexible Hose 24.50"', kws)
    assert sc1 == 1
    sc2, _ = _keyword_match_score("INTER COOLER HOSE INLET NO. 1 SWIFT", kws)
    assert sc2 == 1

    # 2. Two-line 'Part No :\nFLR40936A' extracts cleanly
    schema = DatasetSchema(
        dataset_name="Turbo_Intercooler",
        primary_sheet="Components",
        columns=[
            ColumnSchema(key="product_name", label="Product Name", type="text", sheet_name="Components"),
            ColumnSchema(key="part_no", label="Part No", type="text", sheet_name="Components"),
            ColumnSchema(key="part_material", label="Part Material", type="text", sheet_name="Components"),
            ColumnSchema(key="source_url", label="Source URL", type="url", sheet_name="Components"),
        ],
    )
    bp = SiteExtractionBlueprint(
        domain="durgaengineers.example",
        relevance_keywords=["turbo", "intercooler"],
        field_rules=[
            FieldExtractionRule(column_key="product_name", from_title=True),
            FieldExtractionRule(column_key="part_no", text_labels=["Part No"]),
            FieldExtractionRule(column_key="part_material", structured_block_keys=["Part Material"]),
        ],
    )
    snap = PageSnapshot(
        url="https://durgaengineers.example/product-detail/hose-1",
        domain="durgaengineers.example",
        title="Hump Hose TATA Silicone Hose",
        page_hint="detail",
        structured_blocks=[{"Part Material": "Nitrile Rubber"}],
        main_text="Hump Hose TATA Silicone Hose\nPart No :\nFLR40936A\n",
    )
    res, cov = extract_record_with_blueprint(bp, schema, snap, pre_verified=True, semantically_approved=True)
    assert res.is_relevant is True
    assert res.fields["product_name"] == "Hump Hose TATA Silicone Hose"
    assert res.fields["part_no"] == "FLR40936A"
    assert res.fields["part_material"] == "Nitrile Rubber"
    assert cov == 1.0

    # 3. Orchestrator queues /category/... URLs as listing pages with prefer_live_tab=True
    class _CatLLM(MockLLMClient):
        def plan_research(self, objective, snapshot):
            out = super().plan_research(objective, snapshot)
            out.plan.strategy = "category_navigation"
            return out

        def evaluate_page(self, objective, plan, snapshot):
            return PageEvaluation(
                page_kind="home",
                is_relevant=True,
                reason="Found dedicated Turbo Intercooler category.",
                category_urls=["https://durgaengineers.example/category/turbo-intercooler"],
                relevant_urls=["https://durgaengineers.example/category/turbo-intercooler"],
            )

    app = create_app(Settings(_env_file=None, llm_provider="mock"), llm_client=_CatLLM())
    client = TestClient(app)
    plan = client.post(
        "/api/v1/research/plan",
        json={
            "objective": "Find all turbo intercooler components and their details.",
            "initial_page": {
                "url": "https://durgaengineers.example/",
                "domain": "durgaengineers.example",
                "title": "Durga Engineers",
                "page_hint": "home",
                "candidate_links": [
                    {
                        "handle": "c1",
                        "text": "Turbo Intercooler (9)",
                        "href": "https://durgaengineers.example/category/turbo-intercooler",
                        "section": "main",
                    }
                ],
            },
            "supports_batch": True,
            "batch_size": 12,
        },
    ).json()
    started = client.post(f"/api/v1/research/{plan['id']}/start").json()
    act = started["next_action"]
    assert act["action_type"] == "navigate"
    assert act["target_url"] == "https://durgaengineers.example/category/turbo-intercooler"
    assert act["prefer_live_tab"] is True
    assert "https://durgaengineers.example/category/turbo-intercooler" in act["listing_urls"]


def test_umbrella_query_self_calibrates_to_semantic_listing_eval_across_pages() -> None:
    """Broad queries like 'ATV parts' have titles ('Radiator fits Polaris Sportsman',
    'Starter fits Yamaha Grizzly') that do NOT contain the literal word 'ATV'.
    Orchestrator must auto-detect low keyword recall on Page 1 and evaluate Page 2+
    semantically while still extracting detail pages locally via blueprint!
    """
    from app.engine.llm_client import PageEvaluation

    class _AtvMockLLM(MockLLMClient):
        def __init__(self) -> None:
            self.eval_calls = 0

        def evaluate_page(self, objective, plan, snapshot):
            self.eval_calls += 1
            urls = [l.href for l in snapshot.candidate_links if l.href]
            pg = snapshot.pagination_controls[0].href if snapshot.pagination_controls else None
            return PageEvaluation(
                page_kind="listing",
                is_relevant=True,
                reason="Matched ATV parts semantically.",
                relevant_urls=urls,
                pagination_url=pg,
            )

        def synthesize_blueprint(self, objective, plan, schema, snapshot, sample_fields):
            bp = super().synthesize_blueprint(objective, plan, schema, snapshot, sample_fields)
            bp.relevance_keywords = ["atv"]
            return bp

    llm = _AtvMockLLM()
    app = create_app(Settings(_env_file=None, llm_provider="mock"), llm_client=llm)
    client = TestClient(app)
    domain = "partsasap.example"

    plan = client.post(
        "/api/v1/research/plan",
        json={
            "objective": "Find all ATV parts and collect product names and prices.",
            "initial_page": {
                "url": f"https://{domain}/catalogsearch/result/?q=atv+parts",
                "domain": domain,
                "title": "Search results for atv parts",
                "page_hint": "listing",
                "candidate_links": [
                    {"handle": "a1", "text": "ATV Tire Repair Bag Kit", "href": f"https://{domain}/p1.html", "snippet": "$19.99", "section": "main"},
                    {"handle": "a2", "text": "Radiator fits Polaris Sportsman 500", "href": f"https://{domain}/p2.html", "snippet": "$129.99", "section": "main"},
                    {"handle": "a3", "text": "Starter fits Yamaha Rhino 660", "href": f"https://{domain}/p3.html", "snippet": "$89.99", "section": "main"},
                ],
                "pagination_controls": [
                    {"handle": "pg2", "role": "pagination", "text": "Next", "href": f"https://{domain}/catalogsearch/result/index/?p=2&q=atv+parts", "section": "main"}
                ],
            },
            "supports_batch": True,
            "batch_size": 12,
        },
    ).json()
    task_id = plan["id"]

    pages = {
        f"https://{domain}/p1.html": {"url": f"https://{domain}/p1.html", "domain": domain, "title": "ATV Tire Repair Bag Kit", "page_hint": "detail", "main_text": "ATV Tire Repair Bag Kit\nPrice: $19.99"},
        f"https://{domain}/p2.html": {"url": f"https://{domain}/p2.html", "domain": domain, "title": "Radiator fits Polaris Sportsman 500", "page_hint": "detail", "main_text": "Radiator fits Polaris Sportsman 500\nPrice: $129.99"},
        f"https://{domain}/p3.html": {"url": f"https://{domain}/p3.html", "domain": domain, "title": "Starter fits Yamaha Rhino 660", "page_hint": "detail", "main_text": "Starter fits Yamaha Rhino 660\nPrice: $89.99"},
        f"https://{domain}/catalogsearch/result/index?p=2&q=atv+parts": {
            "url": f"https://{domain}/catalogsearch/result/index?p=2&q=atv+parts",
            "domain": domain,
            "title": "Search results Page 2",
            "page_hint": "listing",
            "candidate_links": [
                {"handle": "a4", "text": "Radiator fits Yamaha Grizzly Kodiak", "href": f"https://{domain}/p4.html", "snippet": "$119.99", "section": "main"},
                {"handle": "a5", "text": "Belt - CVT fits Polaris Magnum 500", "href": f"https://{domain}/p5.html", "snippet": "$44.99", "section": "main"},
            ],
        },
        f"https://{domain}/p4.html": {"url": f"https://{domain}/p4.html", "domain": domain, "title": "Radiator fits Yamaha Grizzly Kodiak", "page_hint": "detail", "main_text": "Radiator fits Yamaha Grizzly Kodiak\nPrice: $119.99"},
        f"https://{domain}/p5.html": {"url": f"https://{domain}/p5.html", "domain": domain, "title": "Belt - CVT fits Polaris Magnum 500", "page_hint": "detail", "main_text": "Belt - CVT fits Polaris Magnum 500\nPrice: $44.99"},
    }

    step = client.post(f"/api/v1/research/{task_id}/start").json()
    while step["next_action"]["action_type"] not in ("finish", "pause_for_user"):
        act = step["next_action"]
        if act["action_type"] == "batch_navigate":
            items = [{"page": pages[u]} for u in act["batch_urls"]]
            step = client.post(f"/api/v1/research/{task_id}/step-batch", json={"items": items}).json()
        else:
            step = client.post(f"/api/v1/research/{task_id}/step", json={"page": pages[act["target_url"]]}).json()

    assert llm.eval_calls == 2  # Both Page 1 and Page 2 evaluated semantically!
    assert len(step["task"]["records"]) == 5  # All 5 ATV parts collected across both pages!


def test_audit_fixes_listing_retry_php_detail_url_blueprint_healing_and_generic_name_dedupe() -> None:
    """Verify the 4 core backend audit fixes:
    1. Failed listing/pagination page auto-retries with prefer_live_tab=True (chain never breaks!)
    2. Product detail URL containing '?p=12345' is extracted as detail (NOT misclassified as search!)
    3. Multi-sample blueprint healing learns missing columns when Detail #1 lacked them
    4. Two distinct SKUs sharing a generic name ('POWER STEERING HOSE') do NOT collapse into 1 row
    """
    from app.engine.normalizer import build_entity_key
    from app.models.research import ColumnSchema

    # Fix #8: Generic product name with distinct URL SKU tokens stays 2 separate entity keys
    gen_schema = DatasetSchema(
        dataset_name="Steering Hoses",
        primary_sheet="Results",
        columns=[
            ColumnSchema(key="product_name", label="Product Name", type="text"),
            ColumnSchema(key="source_url", label="Source URL", type="url"),
        ],
    )
    k1 = build_entity_key(
        {"product_name": "POWER STEERING HOSE"},
        gen_schema,
        "https://durgaengineers.in/product-detail/power-steering-hose-lr2162",
    )
    k2 = build_entity_key(
        {"product_name": "POWER STEERING HOSE"},
        gen_schema,
        "https://durgaengineers.in/product-detail/power-steering-hose-flr2161",
    )
    assert k1 != k2

    # Fix #3, #4, #7: Listing retry + ?p=12345 detail URL + multi-sample blueprint healing
    class _HealLLM(MockLLMClient):
        def __init__(self) -> None:
            self.extract_calls = 0

        def extract_record(self, objective, schema, snapshot):
            self.extract_calls += 1
            return super().extract_record(objective, schema, snapshot)

    llm = _HealLLM()
    app = create_app(Settings(_env_file=None, llm_provider="mock"), llm_client=llm)
    client = TestClient(app)
    domain = "catalog.example"

    plan = client.post(
        "/api/v1/research/plan",
        json={
            "objective": "Find all hydraulic hoses and collect product names, product codes, diameters, pressure ratings, and prices.",
            "initial_page": {
                "url": f"https://{domain}/search?q=hydraulic+hose",
                "domain": domain,
                "title": "Hydraulic Hose Search Page 1",
                "page_hint": "listing",
                "candidate_links": [
                    {
                        "handle": "d1",
                        "text": "Hydraulic Hose Sparse Sample",
                        "href": f"https://{domain}/product.php?p=10001",
                        "snippet": "$25.00",
                        "section": "main",
                    },
                    {
                        "handle": "d2",
                        "text": "Hydraulic Hose Complete Specs",
                        "href": f"https://{domain}/product.php?p=10002",
                        "snippet": "$45.00",
                        "section": "main",
                    },
                ],
                "pagination_controls": [
                    {
                        "handle": "pg2",
                        "role": "pagination",
                        "text": "Next",
                        "href": f"https://{domain}/search?page=2&q=hydraulic+hose",
                        "section": "main",
                    }
                ],
            },
            "supports_batch": True,
            "batch_size": 12,
        },
    ).json()
    tid = plan["id"]

    # Step 1: start -> detail #1 (?p=10001 — PHP detail URL with ?p=!)
    s0 = client.post(f"/api/v1/research/{tid}/start").json()
    assert s0["next_action"]["target_url"] == f"https://{domain}/product.php?p=10001"

    # Detail #1 is SPARSE (missing product_code, diameter, pressure_rating!)
    s1 = client.post(
        f"/api/v1/research/{tid}/step",
        json={
            "page": {
                "url": f"https://{domain}/product.php?p=10001",
                "domain": domain,
                "title": "Hydraulic Hose Sparse Sample",
                "page_hint": "detail",
                "main_text": "Hydraulic Hose Sparse Sample\nPrice: $25.00",
            }
        },
    ).json()
    # Must have extracted ?p=10001 as a detail record (NOT misclassified as search!)
    assert len(s1["task"]["records"]) == 1

    # Next batch has detail #2 (?p=10002) + Page 2 listing; simulate Page 2 failing once!
    s2 = client.post(
        f"/api/v1/research/{tid}/step-batch",
        json={
            "items": [
                {
                    "page": {
                        "url": f"https://{domain}/product.php?p=10002",
                        "domain": domain,
                        "title": "Hydraulic Hose Complete Specs",
                        "page_hint": "detail",
                        "main_text": (
                            "Hydraulic Hose Complete Specs — heavy duty agricultural and industrial "
                            "hydraulic hose assembly engineered for high pressure farm machinery and "
                            "continuous field service across wide temperature ranges.\n"
                            "Product Code: HH-200\nDiameter: 1/2 in\nPressure Rating: 4000 PSI\nPrice: $45.00\n"
                        ),
                    }
                },
                {
                    "page_error": "Transient HTTP 503",
                    "failed_url": f"https://{domain}/search?page=2&q=hydraulic+hose",
                },
            ]
        },
    ).json()
    # Multi-sample blueprint heal fired on Detail #2 (extract_calls == 2) and extracted all specs!
    assert llm.extract_calls == 2
    assert len(s2["task"]["records"]) == 2
    rec2 = next(r for r in s2["task"]["records"] if r["data"].get("product_code") == "HH-200")
    assert rec2["data"]["diameter"] == "1/2 in"

    # Failed Page 2 listing was AUTOMATICALLY re-queued with prefer_live_tab=True (chain NOT broken!)
    assert s2["next_action"]["action_type"] == "navigate"
    assert s2["next_action"]["prefer_live_tab"] is True
    assert "page=2" in s2["next_action"]["target_url"]


def test_loophole_fixes_redirects_www_dedupe_subcategories_wp_pages_infinite_scroll_and_tables() -> None:
    """Comprehensive regression suite covering all 7 deep-audit loophole fixes:
    1. HTTP 301/302 redirect preserves detail tag, semantic approval, preview & thumbnail
    2. www./http/https and /index URL variants collapse in dedupe_url_key without breaking navigable URLs
    3. Nested subcategory URL without '/category/' auto-upgrades to listing instead of extracting 1 fake row
    4. WordPress /page/5/, /page-3, /p/4 URLs auto-reset to Page 1
    5. Infinite scroll runs beyond 5 scrolls and stops automatically after 2 consecutive empty scrolls
    6. Single-page HTML data table extracts all distinct rows on one URL without collapsing them into 1 row
    """
    from app.engine.normalizer import canonicalize_url, dedupe_url_key
    from app.engine.orchestrator import _reset_to_page_one_url

    # --- Fix #3: dedupe_url_key collapses www/http/index while canonicalize_url preserves origin ---
    assert dedupe_url_key("http://www.shop.example/catalog/index?p=2") == dedupe_url_key(
        "https://shop.example/catalog/?p=2"
    )
    assert canonicalize_url("https://www.shop.example/item-1") == "https://www.shop.example/item-1"
    assert canonicalize_url("http://127.0.0.1:8080/item-1") == "http://127.0.0.1:8080/item-1"

    # --- Fix #6: Path-based pagination resets cleanly to Page 1 ---
    assert _reset_to_page_one_url("https://blog.example/hoses/page/5/") == "https://blog.example/hoses"
    assert _reset_to_page_one_url("https://shop.example/parts/page-3") == "https://shop.example/parts"
    assert _reset_to_page_one_url("https://shop.example/parts/p/4?sort=asc") == "https://shop.example/parts?sort=asc"
    assert _reset_to_page_one_url("https://shop.example/parts/page/1/") is None

    # --- Fix #1: HTTP 301/302 redirect preserves semantic approval, preview & image ---
    app = create_app(Settings(_env_file=None, llm_provider="mock"), llm_client=MockLLMClient())
    client = TestClient(app)
    domain = "parts.example"

    plan = client.post(
        "/api/v1/research/plan",
        json={
            "objective": "Find all hydraulic hoses and collect product names, prices, and images.",
            "initial_page": {
                "url": f"https://www.{domain}/hoses",
                "domain": domain,
                "title": "Hydraulic Hoses",
                "page_hint": "listing",
                "candidate_links": [
                    {
                        "handle": "h0",
                        "text": "Hydraulic Hose 96in",
                        "href": f"https://www.{domain}/p/100",
                        "snippet": "$48.00",
                        "section": "main",
                    },
                    {
                        "handle": "h1",
                        "text": "Hydraulic Hose 48in",
                        "href": f"http://{domain}/p/101",
                        "snippet": "$34.50",
                        "image_url": f"https://{domain}/img/101.jpg",
                        "section": "main",
                    },
                    {
                        # Duplicate pointing to same URL with https://www. -> must be deduped!
                        "handle": "h1-dup",
                        "text": "Hydraulic Hose 48in",
                        "href": f"https://www.{domain}/p/101/",
                        "snippet": "$34.50",
                        "section": "main",
                    },
                ],
            },
        },
    ).json()
    tid = plan["id"]
    s0 = client.post(f"/api/v1/research/{tid}/start").json()
    # Deduped: only 2 queued detail URLs despite http:// vs https://www. duplicate on /p/101!
    assert s0["task"]["stats"]["relevant_found"] == 2
    assert s0["next_action"]["target_url"] == f"https://www.{domain}/p/100"

    # Detail #1 learns the site blueprint
    s_bp = client.post(
        f"/api/v1/research/{tid}/step",
        json={
            "requested_url": s0["next_action"]["target_url"],
            "page": {
                "url": f"https://www.{domain}/p/100",
                "domain": domain,
                "title": "Hydraulic Hose 96in",
                "page_hint": "detail",
                "main_text": "Hydraulic Hose 96in\nPrice: $48.00",
            },
        },
    ).json()
    req_url = s_bp["next_action"]["target_url"]
    assert req_url == f"http://{domain}/p/101"

    # Simulate 301 redirect from http://.../p/101 -> https://www.../items/high-pressure-line-101
    # (title omits 'hydraulic hose', and price/image only exist on the listing card — ALL must
    # survive the redirect via requested_url + dedupe_url_key!)
    s1 = client.post(
        f"/api/v1/research/{tid}/step",
        json={
            "requested_url": req_url,
            "page": {
                "url": f"https://www.{domain}/items/high-pressure-line-101",
                "domain": domain,
                "title": "High Pressure Line 48in",
                "page_hint": "detail",
                "main_text": "High Pressure Line 48in\nPart Code: HPL-101\nLength: 48 in",
            },
        },
    ).json()
    assert s1["next_action"]["action_type"] == "finish"
    assert len(s1["task"]["records"]) == 2
    rec_redir = next(
        r for r in s1["task"]["records"] if "high-pressure-line-101" in r["source_urls"][0]
    )
    assert rec_redir["image_url"] == f"https://{domain}/img/101.jpg"
    assert rec_redir["data"]["price"] == "$34.50"

    # --- Fix #2: Nested subcategory page without '/category/' auto-upgrades to listing ---
    plan2 = client.post(
        "/api/v1/research/plan",
        json={
            "objective": "Find all hydraulic hoses and collect product names and prices.",
            "initial_page": {
                "url": f"https://{domain}/hydraulic-hoses",
                "domain": domain,
                "title": "Hydraulic Hoses",
                "page_hint": "listing",
                "candidate_links": [
                    {
                        "handle": "sub1",
                        "text": "1/2 Inch Hydraulic Hose",
                        "href": f"https://{domain}/agriculture/universal/hydraulic-hose/1-2-hydraulic-hose",
                        "snippet": "Browse 1/2 inch hoses",
                        "section": "main",
                    }
                ],
            },
        },
    ).json()
    tid2 = plan2["id"]
    sub_start = client.post(f"/api/v1/research/{tid2}/start").json()
    sub_url = sub_start["next_action"]["target_url"]

    # When visited, that nested URL turns out to be a subcategory listing of 10 hoses (no specs!)
    sub_res = client.post(
        f"/api/v1/research/{tid2}/step",
        json={
            "requested_url": sub_url,
            "page": {
                "url": sub_url,
                "domain": domain,
                "title": "1/2 Inch Hydraulic Hose",
                "page_hint": "listing",
                "candidate_links": [
                    {
                        "handle": f"item-{i}",
                        "text": f"Hydraulic Hose 1/2in x {12 * i}in",
                        "href": f"https://{domain}/hose-half-{i}.html",
                        "snippet": f"${15 + i}.99",
                        "section": "main",
                    }
                    for i in range(1, 11)
                ],
            },
        },
    ).json()
    # Must NOT extract 1 fake record for the subcategory page — must queue its 10 child hoses!
    assert len(sub_res["task"]["records"]) == 0
    assert sub_res["next_action"]["action_type"] == "navigate"
    assert "hose-half-1.html" in sub_res["next_action"]["target_url"]

    # --- Fix #4: Infinite scroll continues past 5 scrolls and stops cleanly after 2 empty scrolls ---
    plan3 = client.post(
        "/api/v1/research/plan",
        json={
            "objective": "Find all hydraulic hoses and collect product names.",
            "initial_page": {
                "url": f"https://{domain}/feed",
                "domain": domain,
                "title": "Hydraulic Hose Feed",
                "page_hint": "listing",
                "has_infinite_scroll": True,
                "candidate_links": [
                    {
                        "handle": "f0",
                        "text": "Hydraulic Hose Feed 0",
                        "href": f"https://{domain}/feed-hose-0",
                        "section": "main",
                    }
                ],
            },
        },
    ).json()
    tid3 = plan3["id"]
    step3 = client.post(f"/api/v1/research/{tid3}/start").json()
    scroll_count = 0
    all_links = [
        {
            "handle": "f0",
            "text": "Hydraulic Hose Feed 0",
            "href": f"https://{domain}/feed-hose-0",
            "section": "main",
        }
    ]
    for _ in range(40):
        act = step3["next_action"]
        if act["action_type"] == "finish":
            break
        if act["action_type"] == "scroll":
            scroll_count += 1
            # First 7 scrolls reveal 1 new hose each (> old cap of 5!); scrolls 8 & 9 reveal 0 -> stops!
            if scroll_count <= 7:
                all_links.append(
                    {
                        "handle": f"f{scroll_count}",
                        "text": f"Hydraulic Hose Feed {scroll_count}",
                        "href": f"https://{domain}/feed-hose-{scroll_count}",
                        "section": "main",
                    }
                )
            step3 = client.post(
                f"/api/v1/research/{tid3}/step",
                json={
                    "page": {
                        "url": f"https://{domain}/feed",
                        "domain": domain,
                        "title": "Hydraulic Hose Feed",
                        "page_hint": "listing",
                        "has_infinite_scroll": True,
                        "candidate_links": list(all_links),
                    }
                },
            ).json()
        else:
            u = act["target_url"]
            num = u.rsplit("-", 1)[-1]
            step3 = client.post(
                f"/api/v1/research/{tid3}/step",
                json={
                    "requested_url": u,
                    "page": {
                        "url": u,
                        "domain": domain,
                        "title": f"Hydraulic Hose Feed {num}",
                        "page_hint": "detail",
                        "main_text": f"Hydraulic Hose Feed {num}\nPrice: $29.99",
                    },
                },
            ).json()
    assert scroll_count == 9  # 7 productive scrolls + 2 empty scrolls -> automatic stop!
    assert len(step3["task"]["records"]) == 8  # Initial item + 7 scrolled items!

    # --- Fix #5: Single-page HTML data table extracts ALL rows without collapsing by shared URL ---
    plan4 = client.post(
        "/api/v1/research/plan",
        json={
            "objective": "Find all hydraulic hoses in this table and collect product names, product codes, diameters, and prices.",
            "initial_page": {
                "url": f"https://{domain}/hose-price-table",
                "domain": domain,
                "title": "Hydraulic Hose Specification & Price Table",
                "page_hint": "listing",
                "candidate_links": [],
                "table_rows": [
                    {"Product Name": "Hydraulic Hose 24in", "Product Code": "HH-24", "Diameter": "1/2 in", "Price": "$18.50"},
                    {"Product Name": "Hydraulic Hose 36in", "Product Code": "HH-36", "Diameter": "1/2 in", "Price": "$24.00"},
                    {"Product Name": "Hydraulic Hose 48in", "Product Code": "HH-48", "Diameter": "3/4 in", "Price": "$32.75"},
                    {"Product Name": "Hydraulic Hose 60in", "Product Code": "HH-60", "Diameter": "3/4 in", "Price": "$39.99"},
                ],
            },
        },
    ).json()
    tid4 = plan4["id"]
    step4 = client.post(f"/api/v1/research/{tid4}/start").json()
    assert step4["next_action"]["action_type"] == "finish"
    assert len(step4["task"]["records"]) == 4
    table_codes = {r["data"]["product_code"] for r in step4["task"]["records"]}
    assert table_codes == {"HH-24", "HH-36", "HH-48", "HH-60"}


def test_head_noun_exclusions_keep_component_modifier_hoses_and_empty_listing_advances_pagination() -> None:
    """Real partsasap.com regression:
    1. 'Hydraulic Hose - Deck Plate Cylinder', 'Used Center Cylinder Rod Hydraulic Hose',
       'Used Accumulator Wing Valve Hydraulic Hose', and 'Hydraulic Pump Hose' MUST be kept
       (the excluded words are application/location modifiers, not the head noun!).
    2. 'Used Hydraulic Hose Flange', 'Hydraulic Hose Clamp', 'Prince Hydraulic Tie-Rod Cylinder',
       and 'Hydraulic Fitting HC-MPX' MUST still be strictly rejected!
    3. An intermediate listing page with 0 matches (e.g. Page 2 of all cylinders) MUST still
       advance pagination to Page 3 instead of snapping the crawl chain!
    """
    from app.engine.blueprint import evaluate_listing_with_blueprint
    from app.models.research import InteractiveElement

    bp = SiteExtractionBlueprint(
        domain="partsasap.example",
        relevance_keywords=["hydraulic", "hose"],
        exclude_keywords=[
            "cylinder", "valve", "pump", "fitting", "coupler", "clamp", "flange", "guard", "tube"
        ],
    )
    plan = ResearchPlan(
        objective_summary="Find all hydraulic hoses",
        target_entity="hydraulic hoses",
        topic_keywords=["hydraulic", "hose"],
    )
    snap = PageSnapshot(
        url="https://partsasap.example/catalogsearch/result/?p=15&q=hydraulic+hose",
        domain="partsasap.example",
        title="Search Results Page 15",
        page_hint="listing",
        candidate_links=[
            # Genuine hydraulic hoses that mention connected components -> MUST BE KEPT!
            InteractiveElement(handle="k1", text='Hydraulic Hose - Deck Plate Cylinder 20" and 22" fits Capello', href="https://partsasap.example/k1.html", section="main"),
            InteractiveElement(handle="k2", text="Used Accumulator Wing Valve Hydraulic Hose Right Side fits John Deere", href="https://partsasap.example/k2.html", section="main"),
            InteractiveElement(handle="k3", text="Used Center Cylinder Rod Hydraulic Hose Right Side fits John Deere", href="https://partsasap.example/k3.html", section="main"),
            InteractiveElement(handle="k4", text="Hydraulic Pump Hose fits Kioti CK20 CK25", href="https://partsasap.example/k4.html", section="main"),
            InteractiveElement(handle="k5", text="Hydraulic Hose - Upper Right Hand on Flow Valve fits Capello", href="https://partsasap.example/k5.html", section="main"),
            # Genuine non-hoses / accessories -> MUST BE STRICTLY REJECTED!
            InteractiveElement(handle="x1", text="Used Hydraulic Hose Flange fits Bobcat S250", href="https://partsasap.example/x1.html", section="main"),
            InteractiveElement(handle="x2", text="Hydraulic Hose Clamp Double 1/2in", href="https://partsasap.example/x2.html", section="main"),
            InteractiveElement(handle="x3", text='Prince Hydraulic Tie-Rod Cylinder 3" x 24" fits Hydraulic Hose and Couplings', href="https://partsasap.example/x3.html", section="main"),
            InteractiveElement(handle="x4", text="Hydraulic Fitting HC-MPX Male NPTF fits Hydraulic Hose and Couplings", href="https://partsasap.example/x4.html", section="main"),
            InteractiveElement(handle="x5", text="Used Hydraulic Suction Tube fits John Deere", href="https://partsasap.example/x5.html", section="main"),
        ],
    )
    ev = evaluate_listing_with_blueprint(bp, plan, snap, visited_canonicals=set())
    assert ev is not None
    kept = set(ev.relevant_urls)
    assert kept == {
        "https://partsasap.example/k1.html",
        "https://partsasap.example/k2.html",
        "https://partsasap.example/k3.html",
        "https://partsasap.example/k4.html",
        "https://partsasap.example/k5.html",
    }

    # Verify empty intermediate listing page (Gemini returns is_relevant=False) STILL queues Page 3!
    class _EmptyPage2LLM(MockLLMClient):
        def evaluate_page(self, objective, plan, snapshot):
            if "p=2" in snapshot.url:
                return PageEvaluation(
                    page_kind="listing",
                    is_relevant=False,
                    reason="Page 2 only contains hydraulic cylinders, no hydraulic hoses.",
                )
            return super().evaluate_page(objective, plan, snapshot)

    app = create_app(Settings(_env_file=None, llm_provider="mock"), llm_client=_EmptyPage2LLM())
    client = TestClient(app)
    domain = "partsasap.example"

    plan_r = client.post(
        "/api/v1/research/plan",
        json={
            "objective": "Find all hydraulic hoses and collect product names.",
            "initial_page": {
                "url": f"https://{domain}/search?q=hydraulic+hose",
                "domain": domain,
                "title": "Hydraulic Hose Search Page 1",
                "page_hint": "listing",
                "candidate_links": [],
                "pagination_controls": [
                    {"handle": "pg2", "role": "pagination", "text": "Next", "href": f"https://{domain}/search?p=2&q=hydraulic+hose", "section": "main"}
                ],
            },
        },
    ).json()
    tid = plan_r["id"]
    s0 = client.post(f"/api/v1/research/{tid}/start").json()
    assert "p=2" in s0["next_action"]["target_url"]

    # Page 2 returns is_relevant=False -> orchestrator MUST still queue Page 3!
    s1 = client.post(
        f"/api/v1/research/{tid}/step",
        json={
            "requested_url": s0["next_action"]["target_url"],
            "page": {
                "url": f"https://{domain}/search?p=2&q=hydraulic+hose",
                "domain": domain,
                "title": "Hydraulic Hose Search Page 2",
                "page_hint": "listing",
                "candidate_links": [
                    {"handle": "c1", "text": "Hydraulic Tie Rod Cylinder", "href": f"https://{domain}/cyl-1.html", "section": "main"}
                ],
                "pagination_controls": [
                    {"handle": "pg3", "role": "pagination", "text": "Next", "href": f"https://{domain}/search?p=3&q=hydraulic+hose", "section": "main"}
                ],
            },
        },
    ).json()
    assert s1["next_action"]["action_type"] == "navigate"
    assert "p=3" in s1["next_action"]["target_url"]










