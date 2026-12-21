"""End-to-end tests proving Dataloom's domain-agnostic research engine on two distinct domains."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_authed_client() -> tuple[TestClient, dict[str, str]]:
    settings = Settings(
        _env_file=None,
        database_url="sqlite:///:memory:",
        jwt_secret_key="research-engine-test-secret-key-at-least-32-bytes",
        llm_provider="mock",
    )
    client = TestClient(create_app(settings))
    signup = client.post(
        "/api/v1/auth/signup",
        json={"email": "researcher@example.com", "password": "Password123!", "display_name": "Tester"},
    )
    assert signup.status_code == 201
    token = signup.json()["access_token"]
    return client, {"Authorization": f"Bearer {token}"}


def test_mvp_scenario_a_agricultural_hoses_multipage_merge_and_dedupe() -> None:
    """Test A: Supplier website research with search, pagination, filtering, merging & dedupe."""
    client, headers = _make_authed_client()

    # 1. User opens supplier homepage and enters natural-language instruction
    plan_resp = client.post(
        "/api/v1/research/plan",
        headers=headers,
        json={
            "objective": (
                "Find all agricultural hoses available on this website. "
                "Collect their product names, product codes, diameters, materials, "
                "pressure ratings, lengths, and prices."
            ),
            "initial_page": {
                "url": "https://agrisupply.example/home",
                "domain": "agrisupply.example",
                "title": "AgriSupply Industrial Catalog",
                "page_hint": "home",
                "search_inputs": [
                    {
                        "handle": "el-search-1",
                        "tag": "input",
                        "input_type": "search",
                        "placeholder": "Search catalog...",
                        "section": "header",
                    }
                ],
            },
        },
    )
    assert plan_resp.status_code == 201
    task = plan_resp.json()
    task_id = task["id"]
    assert task["status"] == "awaiting_approval"
    assert task["ai_disclosure"]["is_mock_mode"] is True
    assert task["research_plan"]["strategy"] == "site_search"

    col_labels = [c["label"] for c in task["schema_def"]["columns"]]
    assert "Product Name" in col_labels
    assert "Product Code" in col_labels
    assert "Diameter" in col_labels
    assert "Material" in col_labels
    assert "Pressure Rating" in col_labels
    assert "Price" in col_labels
    assert "Source URL" in col_labels

    # 2. User approves and starts the research -> engine tells extension to run site search
    start_resp = client.post(f"/api/v1/research/{task_id}/start", headers=headers)
    assert start_resp.status_code == 200
    assert start_resp.json()["next_action"]["action_type"] == "search"
    assert start_resp.json()["next_action"]["target_handle"] == "el-search-1"

    # 3. Search results page 1 (2 relevant hoses + 1 unrelated sprinkler + pagination to page 2)
    step1 = client.post(
        f"/api/v1/research/{task_id}/step",
        headers=headers,
        json={
            "page": {
                "url": "https://agrisupply.example/search?q=agricultural+hoses&page=1",
                "domain": "agrisupply.example",
                "title": "Search Results - Page 1",
                "page_hint": "listing",
                "candidate_links": [
                    {
                        "handle": "lnk-1",
                        "text": "Heavy Duty Agricultural Spray Hose",
                        "href": "https://agrisupply.example/products/hose-101?utm_source=search",
                        "snippet": "$145.00 - High pressure farm spray hose",
                        "section": "main",
                    },
                    {
                        "handle": "lnk-2",
                        "text": "Decorative Lawn Sprinkler Nozzle",
                        "href": "https://agrisupply.example/products/sprinkler-9",
                        "snippet": "$19.99 - Backyard garden sprinkler",
                        "section": "main",
                    },
                    {
                        "handle": "lnk-3",
                        "text": "PVC Agricultural Suction Hose",
                        "href": "https://agrisupply.example/products/hose-202",
                        "snippet": "$210.00 - Reinforced irrigation suction hose",
                        "section": "main",
                    },
                ],
                "pagination_controls": [
                    {
                        "handle": "pg-next",
                        "text": "Next Page",
                        "href": "https://agrisupply.example/search?q=agricultural+hoses&page=2",
                        "section": "main",
                    }
                ],
            }
        },
    )
    assert step1.status_code == 200
    s1 = step1.json()
    assert s1["task"]["stats"]["pages_skipped"] >= 1  # Sprinkler filtered out!
    assert s1["next_action"]["action_type"] == "navigate"
    assert s1["next_action"]["target_url"] == "https://agrisupply.example/products/hose-101"

    # 4. Detail page for Hose 101 (notice Price was only on listing page -> must MERGE!)
    step2 = client.post(
        f"/api/v1/research/{task_id}/step",
        headers=headers,
        json={
            "page": {
                "url": "https://agrisupply.example/products/hose-101",
                "domain": "agrisupply.example",
                "title": "Heavy Duty Agricultural Spray Hose - AgriSupply",
                "page_hint": "detail",
                "main_text": (
                    "Heavy Duty Agricultural Spray Hose\n"
                    "Product Code: AG-HOSE-101\n"
                    "Diameter: 19 mm\n"
                    "Material: Braided EPDM Rubber\n"
                    "Pressure Rating: 40 bar\n"
                    "Length: 50 m\n"
                ),
            }
        },
    )
    assert step2.status_code == 200
    assert step2.json()["next_action"]["target_url"] == "https://agrisupply.example/products/hose-202"

    # 5. Detail page for Hose 202 (missing Length -> must remain None and appear in missing_fields)
    step3 = client.post(
        f"/api/v1/research/{task_id}/step",
        headers=headers,
        json={
            "page": {
                "url": "https://agrisupply.example/products/hose-202",
                "domain": "agrisupply.example",
                "title": "PVC Agricultural Suction Hose - AgriSupply",
                "page_hint": "detail",
                "main_text": (
                    "PVC Agricultural Suction Hose\n"
                    "Product Code: AG-HOSE-202\n"
                    "Diameter: 50 mm\n"
                    "Material: Helix PVC\n"
                    "Pressure Rating: 10 bar\n"
                    "Price: $210.00\n"
                ),
            }
        },
    )
    assert step3.status_code == 200
    assert step3.json()["next_action"]["target_url"] == (
        "https://agrisupply.example/search?page=2&q=agricultural+hoses"
    )

    # 6. Search results page 2 contains a duplicate of Hose 101 (with different URL alias) + no more pages
    step4 = client.post(
        f"/api/v1/research/{task_id}/step",
        headers=headers,
        json={
            "page": {
                "url": "https://agrisupply.example/search?page=2&q=agricultural+hoses",
                "domain": "agrisupply.example",
                "title": "Search Results - Page 2",
                "page_hint": "listing",
                "candidate_links": [
                    {
                        "handle": "lnk-dup",
                        "text": "Heavy Duty Agricultural Spray Hose",
                        "href": "https://agrisupply.example/catalog/ag-hose-101-promo",
                        "snippet": "$145.00",
                        "section": "main",
                    }
                ],
            }
        },
    )
    assert step4.status_code == 200
    assert step4.json()["next_action"]["target_url"] == (
        "https://agrisupply.example/catalog/ag-hose-101-promo"
    )

    # 7. Visit duplicate alias page -> same Product Code AG-HOSE-101 must deduplicate into 1 record!
    step5 = client.post(
        f"/api/v1/research/{task_id}/step",
        headers=headers,
        json={
            "page": {
                "url": "https://agrisupply.example/catalog/ag-hose-101-promo",
                "domain": "agrisupply.example",
                "title": "Heavy Duty Agricultural Spray Hose - Promo",
                "page_hint": "detail",
                "main_text": (
                    "Heavy Duty Agricultural Spray Hose\n"
                    "Product Code: AG-HOSE-101\n"
                    "Diameter: 19 mm\n"
                    "Material: Braided EPDM Rubber\n"
                ),
            }
        },
    )
    assert step5.status_code == 200
    final_data = step5.json()
    assert final_data["next_action"]["action_type"] == "finish"
    assert final_data["task"]["status"] == "completed"

    records = final_data["task"]["records"]
    assert len(records) == 2  # Deduplicated!

    hose_101 = next(r for r in records if r["data"]["product_code"] == "AG-HOSE-101")
    assert hose_101["data"]["price"] == "$145.00"  # Merged from listing preview!
    assert hose_101["data"]["diameter"] == "19 mm"  # Merged from detail page!
    assert len(hose_101["source_urls"]) == 2  # Both URLs tracked cleanly!

    hose_202 = next(r for r in records if r["data"]["product_code"] == "AG-HOSE-202")
    assert hose_202["data"]["length"] is None  # Never fabricated!
    assert "Length" in hose_202["missing_fields"]

    # Lightweight history metadata saved automatically in SQLite
    hist = client.get("/api/v1/research/history", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()) == 1
    assert hist.json()[0]["domain"] == "agrisupply.example"
    assert hist.json()[0]["records_extracted"] == 2


def test_mvp_scenario_b_paneer_recipes_uses_same_engine_with_different_schema() -> None:
    """Test B: Completely different domain (recipes) through the exact same general-purpose engine."""
    client, headers = _make_authed_client()

    plan_resp = client.post(
        "/api/v1/research/plan",
        headers=headers,
        json={
            "objective": (
                "Find all recipes containing paneer on this website. "
                "Collect recipe names, ingredients, quantities, cooking time, servings, and instructions."
            ),
            "initial_page": {
                "url": "https://cookbooks.example/",
                "domain": "cookbooks.example",
                "title": "Home Cooking Recipes",
                "page_hint": "home",
                "search_inputs": [
                    {
                        "handle": "recipe-search",
                        "tag": "input",
                        "input_type": "search",
                        "placeholder": "Search recipes...",
                        "section": "header",
                    }
                ],
            },
        },
    )
    assert plan_resp.status_code == 201
    task = plan_resp.json()
    task_id = task["id"]

    col_labels = [c["label"] for c in task["schema_def"]["columns"]]
    assert "Recipe Name" in col_labels
    assert "Ingredients" in col_labels
    assert "Cooking Time" in col_labels
    assert "Servings" in col_labels
    assert "Instructions" in col_labels
    assert "Product Code" not in col_labels  # Dynamically generated — zero hose bleed-over!

    start_resp = client.post(f"/api/v1/research/{task_id}/start", headers=headers)
    assert start_resp.json()["next_action"]["action_type"] == "search"

    # Listing page with 1 paneer recipe + 1 sidebar recommendation + 1 unrelated dish
    step1 = client.post(
        f"/api/v1/research/{task_id}/step",
        headers=headers,
        json={
            "page": {
                "url": "https://cookbooks.example/search?q=paneer",
                "domain": "cookbooks.example",
                "title": "Search Results for Paneer",
                "page_hint": "listing",
                "candidate_links": [
                    {
                        "handle": "r-1",
                        "text": "Palak Paneer Recipe",
                        "href": "https://cookbooks.example/recipes/palak-paneer",
                        "snippet": "Creamy spinach and paneer curry",
                        "section": "main",
                    },
                    {
                        "handle": "r-2",
                        "text": "Butter Chicken Curry",
                        "href": "https://cookbooks.example/recipes/butter-chicken",
                        "snippet": "Classic tomato chicken curry",
                        "section": "main",
                    },
                    {
                        "handle": "r-sidebar",
                        "text": "Paneer Tikka Ad",
                        "href": "https://cookbooks.example/recipes/paneer-tikka-promo",
                        "snippet": "Recommended for you",
                        "section": "sidebar",
                    },
                ],
            }
        },
    )
    assert step1.status_code == 200
    assert step1.json()["task"]["stats"]["pages_skipped"] == 2  # Chicken + sidebar skipped!
    assert step1.json()["next_action"]["target_url"] == (
        "https://cookbooks.example/recipes/palak-paneer"
    )

    # Visit Palak Paneer detail page
    step2 = client.post(
        f"/api/v1/research/{task_id}/step",
        headers=headers,
        json={
            "page": {
                "url": "https://cookbooks.example/recipes/palak-paneer",
                "domain": "cookbooks.example",
                "title": "Palak Paneer Recipe | Home Cooking",
                "page_hint": "detail",
                "main_text": (
                    "Palak Paneer Recipe\n"
                    "Cooking Time: 30 minutes\n"
                    "Servings: 4\n"
                    "Ingredients:\n"
                    "- 250g paneer cubes\n"
                    "- 300g fresh spinach\n"
                    "- 2 tomatoes\n"
                    "Quantities: 250g paneer, 300g spinach, 2 tomatoes\n"
                    "Instructions:\n"
                    "1. Blanch spinach and puree smoothly.\n"
                    "2. Simmer spices with puree and fold in paneer cubes.\n"
                ),
            }
        },
    )
    assert step2.status_code == 200
    final_task = step2.json()["task"]
    assert final_task["status"] == "completed"
    assert len(final_task["records"]) == 1

    rec = final_task["records"][0]["data"]
    assert rec["recipe_name"] == "Palak Paneer Recipe"
    assert rec["servings"] == 4
    assert rec["cooking_time"] == "30 minutes"
    assert isinstance(rec["ingredients"], list) and len(rec["ingredients"]) == 3
    assert "Blanch spinach" in rec["instructions"]


def test_controls_schema_edit_limits_captcha_pause_and_retry() -> None:
    """Verify user controls: editable schema, page limit notice, CAPTCHA pause, and failed retry."""
    client, headers = _make_authed_client()

    plan_resp = client.post(
        "/api/v1/research/plan",
        headers=headers,
        json={
            "objective": "Find all upcoming tech events on this website and collect dates and venues.",
            "initial_page": {
                "url": "https://events.example/list",
                "domain": "events.example",
                "title": "Tech Events",
                "page_hint": "listing",
                "candidate_links": [
                    {
                        "handle": "e-1",
                        "text": "AI Tech Event 2026",
                        "href": "https://events.example/e/ai-2026",
                        "snippet": "Upcoming tech event in Bengaluru",
                        "section": "main",
                    },
                    {
                        "handle": "e-2",
                        "text": "Cloud Tech Event 2026",
                        "href": "https://events.example/e/cloud-2026",
                        "snippet": "Upcoming tech event in Pune",
                        "section": "main",
                    },
                ],
            },
            "limits": {"max_pages": 2, "max_duration_seconds": 120},
        },
    )
    task = plan_resp.json()
    task_id = task["id"]

    # User customizes columns before starting (adds custom column 'Ticket Type')
    custom_schema = task["schema_def"]
    custom_schema["columns"].append(
        {"key": "ticket_type", "label": "Ticket Type", "type": "text", "sheet_name": custom_schema["primary_sheet"]}
    )
    cfg_resp = client.patch(
        f"/api/v1/research/{task_id}/config",
        headers=headers,
        json={"schema_def": custom_schema, "limits": {"max_pages": 2, "max_duration_seconds": 120}},
    )
    assert cfg_resp.status_code == 200
    assert any(c["key"] == "ticket_type" for c in cfg_resp.json()["schema_def"]["columns"])

    # Start immediately evaluates listing page (page 1 of 2) and queues e-1 & e-2
    start = client.post(f"/api/v1/research/{task_id}/start", headers=headers).json()
    assert start["next_action"]["target_url"] == "https://events.example/e/ai-2026"

    # Simulate CAPTCHA blocker on e-1 -> must PAUSE and never bypass!
    captcha_step = client.post(
        f"/api/v1/research/{task_id}/step",
        headers=headers,
        json={
            "page": {
                "url": "https://events.example/e/ai-2026",
                "domain": "events.example",
                "title": "Verify you are human",
                "detected_blocker": "captcha",
            }
        },
    ).json()
    assert captcha_step["task"]["status"] == "paused"
    assert captcha_step["next_action"]["action_type"] == "pause_for_user"
    assert "CAPTCHA" in captcha_step["next_action"]["reason"]

    # Resume -> continues to e-2, then simulate network failure -> retry-failed requeues it
    resumed = client.post(f"/api/v1/research/{task_id}/resume", headers=headers).json()
    assert resumed["task"]["status"] == "running"
    assert resumed["next_action"]["target_url"] == "https://events.example/e/cloud-2026"

    err_step = client.post(
        f"/api/v1/research/{task_id}/step",
        headers=headers,
        json={"page_error": "HTTP 503 Timeout", "failed_url": "https://events.example/e/cloud-2026"},
    ).json()
    assert err_step["task"]["stats"]["pages_failed"] == 1

    retried = client.post(f"/api/v1/research/{task_id}/retry-failed", headers=headers).json()
    assert retried["task"]["status"] == "running"
    assert retried["next_action"]["target_url"] == "https://events.example/e/cloud-2026"

    # Visit e-2 -> reaches max_pages=2 cleanly and notifies user
    done_step = client.post(
        f"/api/v1/research/{task_id}/step",
        headers=headers,
        json={
            "page": {
                "url": "https://events.example/e/cloud-2026",
                "domain": "events.example",
                "title": "Cloud Tech Event 2026",
                "page_hint": "detail",
                "main_text": "Cloud Tech Event 2026\nDate: 2026-11-15\nVenue: Pune Convention Center\nTicket Type: Free",
            }
        },
    ).json()
    assert done_step["task"]["status"] == "completed"
    assert done_step["task"]["stats"]["limit_reached"] is True
    assert len(done_step["task"]["records"]) == 1
    rec_id = done_step["task"]["records"][0]["id"]

    # User edits record inline before export
    patched = client.patch(
        f"/api/v1/research/{task_id}/records/{rec_id}",
        headers=headers,
        json={"data": {"venue": "Pune Grand Convention Hall"}},
    )
    assert patched.status_code == 200
    assert patched.json()["data"]["venue"] == "Pune Grand Convention Hall"
