"""Tests for real-website hardening: Gemini schema compatibility, 429 backoff, direct listing, & Load More."""

from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.config import Settings
from app.engine.llm_client import (
    GeminiLLMClient,
    _GeminiExtractionResult,
    _GeminiKV,
    _GeminiListingPreview,
    _GeminiPageEvaluation,
)
from app.main import create_app
from app.models.research import ColumnSchema, DatasetSchema, PageSnapshot, ResearchPlan


class _FlakyGeminiModels:
    """Simulates Gemini Free-Tier 429 rate limits before returning structured JSON."""

    def __init__(self, parsed_response) -> None:
        self.calls = 0
        self._parsed = parsed_response
        self.last_schema = None

    def generate_content(self, *, model, contents, config):
        self.calls += 1
        self.last_schema = config.response_schema
        if self.calls <= 2:
            raise RuntimeError("429 RESOURCE_EXHAUSTED: Please retry in 2s.")
        return SimpleNamespace(parsed=self._parsed, text=self._parsed.model_dump_json())


def test_gemini_client_retries_429_and_uses_strict_gemini_safe_schemas() -> None:
    sleeps: list[float] = []
    expected = _GeminiExtractionResult(
        is_relevant=True,
        reason="Matched product specs on page.",
        fields=[
            _GeminiKV(key="product_name", value="AgriFlex Hose"),
            _GeminiKV(key="price", value="$129.00"),
            _GeminiKV(key="length", value=None),
        ],
    )
    fake_models = _FlakyGeminiModels(expected)
    fake_sdk = SimpleNamespace(models=fake_models)

    client = GeminiLLMClient(
        api_key="fake-key",
        genai_client=fake_sdk,
        sleep_fn=lambda s: sleeps.append(s),
    )

    schema = DatasetSchema(
        dataset_name="Hoses",
        columns=[
            ColumnSchema(key="product_name", label="Product Name", type="text"),
            ColumnSchema(key="price", label="Price", type="currency"),
            ColumnSchema(key="length", label="Length", type="text"),
        ],
    )
    snap = PageSnapshot(
        url="https://shop.example/agriflex",
        domain="shop.example",
        title="AgriFlex Hose",
        main_text="AgriFlex Hose $129.00",
    )

    result = client.extract_record("Find hoses", schema, snap)
    assert fake_models.calls == 3  # Retried twice on 429 and succeeded on attempt 3
    assert len(sleeps) == 2
    assert fake_models.last_schema is _GeminiExtractionResult
    assert result.is_relevant is True
    assert result.fields == {
        "product_name": "AgriFlex Hose",
        "price": "$129.00",
        "length": None,
    }

    # Also verify _GeminiPageEvaluation converts listing previews cleanly
    eval_parsed = _GeminiPageEvaluation(
        page_kind="listing",
        is_relevant=True,
        reason="Listing page",
        relevant_urls=["https://shop.example/p1"],
        listing_previews=[
            _GeminiListingPreview(
                url="https://shop.example/p1",
                fields=[_GeminiKV(key="__price__", value="$99.00")],
            )
        ],
        pagination_handle="dl-load-more",
    )
    eval_models = _FlakyGeminiModels(eval_parsed)
    eval_client = GeminiLLMClient(
        api_key="fake-key",
        genai_client=SimpleNamespace(models=eval_models),
        sleep_fn=lambda _s: None,
    )
    ev = eval_client.evaluate_page(
        "Find hoses",
        ResearchPlan(objective_summary="Find hoses", target_entity="hoses"),
        snap,
    )
    assert ev.pagination_handle == "dl-load-more"
    assert ev.listing_previews[0].fields == {"__price__": "$99.00"}


def test_direct_listing_and_button_load_more_pagination() -> None:
    """When already on a category listing page with a Load More button, harvest directly."""
    settings = Settings(_env_file=None, llm_provider="mock")
    client = TestClient(create_app(settings))

    # User is ALREADY on a category page that ALSO has a header search bar + Load More button
    plan_resp = client.post(
        "/api/v1/research/plan",
        json={
            "objective": "Find all agricultural hoses and collect product names and prices.",
            "initial_page": {
                "url": "https://store.example/collections/agricultural-hoses",
                "domain": "store.example",
                "title": "Agricultural Hoses Collection",
                "page_hint": "listing",
                "search_inputs": [
                    {"handle": "hdr-search", "tag": "input", "input_type": "search", "section": "header"}
                ],
                "candidate_links": [
                    {
                        "handle": "item-1",
                        "text": "EPDM Agricultural Hose",
                        "href": "https://store.example/products/epdm-hose",
                        "snippet": "$120.00",
                        "section": "main",
                    }
                ],
                "pagination_controls": [
                    {
                        "handle": "btn-load-more",
                        "tag": "button",
                        "role": "pagination",
                        "text": "Load More",
                        "href": None,
                        "section": "main",
                    }
                ],
            },
        },
    )
    assert plan_resp.status_code == 201
    task = plan_resp.json()
    assert task["research_plan"]["strategy"] == "direct_listing"  # Skips redundant search!

    # Start immediately navigates to first product detail page
    s0 = client.post(f"/api/v1/research/{task['id']}/start").json()
    assert s0["next_action"]["action_type"] == "navigate"
    assert s0["next_action"]["target_url"] == "https://store.example/products/epdm-hose"

    # After finishing detail page 1, orchestrator triggers button-based Load More!
    s1 = client.post(
        f"/api/v1/research/{task['id']}/step",
        json={
            "page": {
                "url": "https://store.example/products/epdm-hose",
                "domain": "store.example",
                "title": "EPDM Agricultural Hose",
                "page_hint": "detail",
                "main_text": "EPDM Agricultural Hose\nPrice: $120.00",
            }
        },
    ).json()
    assert s1["next_action"]["action_type"] == "paginate"
    assert s1["next_action"]["target_handle"] == "btn-load-more"


def test_gemini_schema_400_falls_back_to_json_mode_cleanly() -> None:
    """If Gemini rejects response_schema with 400 INVALID_ARGUMENT, fallback to JSON mode."""
    expected = _GeminiExtractionResult(
        is_relevant=True,
        reason="Extracted via JSON fallback.",
        fields=[_GeminiKV(key="product_name", value="Hydraulic Hose X")],
    )

    class _SchemaRejectingModels:
        def __init__(self) -> None:
            self.calls = 0

        def generate_content(self, *, model, contents, config):
            self.calls += 1
            if getattr(config, "response_schema", None) is not None:
                raise RuntimeError(
                    "400 INVALID_ARGUMENT: The specified schema produces a constraint that has too many states."
                )
            return SimpleNamespace(parsed=None, text=expected.model_dump_json())

    models = _SchemaRejectingModels()
    client = GeminiLLMClient(
        api_key="fake-key",
        genai_client=SimpleNamespace(models=models),
        sleep_fn=lambda _s: None,
    )
    schema = DatasetSchema(
        dataset_name="Hoses",
        columns=[ColumnSchema(key="product_name", label="Product Name", type="text")],
    )
    snap = PageSnapshot(
        url="https://partsasap.com/hose-x",
        domain="partsasap.com",
        title="Hydraulic Hose X",
        main_text="Hydraulic Hose X",
    )

    result = client.extract_record("Find hoses", schema, snap)
    assert models.calls == 2
    assert result.is_relevant is True
    assert result.fields["product_name"] == "Hydraulic Hose X"


def test_router_returns_friendly_key_safe_error_instead_of_blank_500() -> None:
    """Verify upstream Gemini errors return readable 429/502 JSON without leaking API keys."""

    class _BrokenKeyLLM:
        provider_name = "gemini"
        is_mock = False

        def plan_research(self, objective, snapshot):
            raise RuntimeError("403 PERMISSION_DENIED: API_KEY_INVALID for key AIzaFakeSecret1234567890")

    client = TestClient(create_app(Settings(_env_file=None), llm_client=_BrokenKeyLLM()))  # type: ignore[arg-type]
    resp = client.post(
        "/api/v1/research/plan",
        json={
            "objective": "Find all hydraulic hoses on partsasap.com",
            "initial_page": {"url": "https://partsasap.com/", "domain": "partsasap.com"},
        },
    )
    assert resp.status_code == 502
    detail = resp.json()["detail"]
    assert "Gemini API key was rejected" in detail
    assert "AIzaFakeSecret" not in detail


def test_gemini_retired_model_404_auto_upgrades_to_recommended_model() -> None:
    """If an older model returns 404 with a recommended replacement, switch automatically."""
    expected = _GeminiExtractionResult(
        is_relevant=True,
        reason="Auto-upgraded model extracted cleanly.",
        fields=[_GeminiKV(key="product_name", value="Radiator Hose")],
    )
    seen_models: list[str] = []

    class _RetiredModelMock:
        def generate_content(self, *, model, contents, config):
            seen_models.append(model)
            if model == "gemini-2.5-flash":
                raise RuntimeError(
                    "404 NOT_FOUND. This model models/gemini-2.5-flash is no longer available "
                    "to new users. Please update your code to use models/gemini-3.5-flash-lite."
                )
            return SimpleNamespace(parsed=expected, text=expected.model_dump_json())

    client = GeminiLLMClient(
        api_key="fake-key",
        model="gemini-2.5-flash",
        genai_client=SimpleNamespace(models=_RetiredModelMock()),
        sleep_fn=lambda _s: None,
    )
    schema = DatasetSchema(
        dataset_name="Hoses",
        columns=[ColumnSchema(key="product_name", label="Product Name", type="text")],
    )
    snap = PageSnapshot(
        url="https://partsasap.com/hose-1",
        domain="partsasap.com",
        title="Radiator Hose",
        main_text="Radiator Hose",
    )

    result = client.extract_record("Find radiator hoses", schema, snap)
    assert seen_models == ["gemini-2.5-flash", "gemini-3.5-flash-lite"]
    assert result.fields["product_name"] == "Radiator Hose"

