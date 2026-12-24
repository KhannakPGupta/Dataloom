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

