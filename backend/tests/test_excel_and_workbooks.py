"""Tests for Excel (.xlsx), CSV, JSON exports, saved workbooks, and Continue-Later merging."""

import io
import json

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.config import Settings
from app.main import create_app


def _make_client() -> TestClient:
    settings = Settings(
        _env_file=None,
        database_url="sqlite:///:memory:",
        jwt_secret_key="excel-export-test-secret-key-at-least-32-bytes",
        llm_provider="mock",
    )
    return TestClient(create_app(settings))


def _signup_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/signup",
        json={"email": email, "password": "Password123!"},
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _run_hose_task(
    client: TestClient,
    headers: dict[str, str],
    *,
    domain: str,
    hoses: list[dict],
    continue_workbook_id: str | None = None,
) -> str:
    plan_payload: dict = {
        "objective": (
            "Find all agricultural hoses on this website and collect their product names, "
            "product codes, diameters, materials, lengths, and prices."
        ),
        "initial_page": {
            "url": f"https://{domain}/catalog",
            "domain": domain,
            "title": f"{domain} Catalog",
            "page_hint": "listing",
            "candidate_links": [
                {
                    "handle": f"h-{i}",
                    "text": h["name"],
                    "href": f"https://{domain}/p/{h['slug']}",
                    "snippet": f"{h['price']} - agricultural hose",
                    "section": "main",
                }
                for i, h in enumerate(hoses)
            ],
        },
    }
    if continue_workbook_id:
        plan_payload["continue_workbook_id"] = continue_workbook_id

    plan_resp = client.post("/api/v1/research/plan", headers=headers, json=plan_payload)
    assert plan_resp.status_code == 201
    task_id = plan_resp.json()["id"]

    start_resp = client.post(f"/api/v1/research/{task_id}/start", headers=headers)
    assert start_resp.status_code == 200

    for h in hoses:
        step = client.post(
            f"/api/v1/research/{task_id}/step",
            headers=headers,
            json={
                "page": {
                    "url": f"https://{domain}/p/{h['slug']}",
                    "domain": domain,
                    "title": f"{h['name']} - {domain}",
                    "page_hint": "detail",
                    "main_text": h["text"],
                }
            },
        )
        assert step.status_code == 200

    return task_id


def test_excel_csv_json_export_formatting_for_agricultural_hoses() -> None:
    client = _make_client()
    headers = _signup_headers(client, "alice@example.com")

    task_id = _run_hose_task(
        client,
        headers,
        domain="supplier-a.example",
        hoses=[
            {
                "name": "Heavy Duty Agricultural Spray Hose",
                "slug": "hose-101",
                "price": "$145.00",
                "text": (
                    "Heavy Duty Agricultural Spray Hose\n"
                    "Product Code: AG-HOSE-101\n"
                    "Diameter: 19 mm\n"
                    "Material: EPDM Rubber\n"
                    "Length: 50 m\n"
                ),
            },
            {
                "name": "PVC Agricultural Suction Hose",
                "slug": "hose-202",
                "price": "$210.00",
                "text": (
                    "PVC Agricultural Suction Hose\n"
                    "Product Code: AG-HOSE-202\n"
                    "Diameter: 50 mm\n"
                    "Material: Helix PVC\n"
                ),
            },
        ],
    )

    # 1. Export formatted Excel (.xlsx)
    xlsx_resp = client.get(
        f"/api/v1/research/{task_id}/export",
        headers=headers,
        params={"format": "xlsx", "filename": "Agricultural Hoses Research"},
    )
    assert xlsx_resp.status_code == 200
    assert (
        xlsx_resp.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert 'filename="Agricultural_Hoses_Research.xlsx"' in xlsx_resp.headers["content-disposition"]

    # Re-open with openpyxl and inspect formatting details
    wb = load_workbook(io.BytesIO(xlsx_resp.content))
    assert "Research Summary" in wb.sheetnames
    data_ws = wb.worksheets[0]
    assert data_ws.freeze_panes == "A2"
    assert data_ws.auto_filter.ref is not None

    headers_row = [data_ws.cell(row=1, column=c).value for c in range(1, data_ws.max_column + 1)]
    assert "Product Name" in headers_row
    assert "Product Code" in headers_row
    assert "Length" in headers_row
    assert "Source URL" in headers_row

    # 2 unique data rows + 1 header row = 3 rows
    assert data_ws.max_row == 3

    # Source URL column has real clickable hyperlinks
    url_col = headers_row.index("Source URL") + 1
    link_cell = data_ws.cell(row=2, column=url_col)
    assert link_cell.hyperlink is not None
    assert link_cell.hyperlink.target == "https://supplier-a.example/p/hose-101"

    # Missing Length on Hose 202 stays blank (None) — never fabricated
    len_col = headers_row.index("Length") + 1
    assert data_ws.cell(row=3, column=len_col).value is None

    # Auto-fitted readable column widths
    assert data_ws.column_dimensions["A"].width >= 14
    wb.close()

    # 2. Export CSV & JSON
    csv_resp = client.get(f"/api/v1/research/{task_id}/export?format=csv", headers=headers)
    assert csv_resp.status_code == 200
    csv_text = csv_resp.content.decode("utf-8-sig")
    assert "AG-HOSE-101" in csv_text and "AG-HOSE-202" in csv_text

    json_resp = client.get(f"/api/v1/research/{task_id}/export?format=json", headers=headers)
    assert json_resp.status_code == 200
    json_body = json.loads(json_resp.text)
    assert json_body["record_count"] == 2


def test_excel_export_formatting_for_paneer_recipes_multiline_and_numbers() -> None:
    client = _make_client()
    headers = _signup_headers(client, "chef@example.com")

    plan = client.post(
        "/api/v1/research/plan",
        headers=headers,
        json={
            "objective": (
                "Find all recipes containing paneer on this website. "
                "Collect recipe names, ingredients, cooking time, servings, and instructions."
            ),
            "initial_page": {
                "url": "https://cookbooks.example/paneer",
                "domain": "cookbooks.example",
                "title": "Paneer Recipes",
                "page_hint": "listing",
                "candidate_links": [
                    {
                        "handle": "r1",
                        "text": "Palak Paneer",
                        "href": "https://cookbooks.example/recipes/palak-paneer",
                        "snippet": "Paneer spinach recipe",
                        "section": "main",
                    }
                ],
            },
        },
    )
    task_id = plan.json()["id"]
    client.post(f"/api/v1/research/{task_id}/start", headers=headers)
    client.post(
        f"/api/v1/research/{task_id}/step",
        headers=headers,
        json={
            "page": {
                "url": "https://cookbooks.example/recipes/palak-paneer",
                "domain": "cookbooks.example",
                "title": "Palak Paneer | Cookbooks",
                "page_hint": "detail",
                "main_text": (
                    "Palak Paneer\n"
                    "Cooking Time: 30 minutes\n"
                    "Servings: 4\n"
                    "Ingredients:\n"
                    "- 250g paneer cubes\n"
                    "- 300g spinach\n"
                    "Instructions:\n"
                    "1. Blanch spinach.\n"
                    "2. Simmer with spices and paneer.\n"
                ),
            }
        },
    )

    resp = client.get(f"/api/v1/research/{task_id}/export?format=xlsx", headers=headers)
    assert resp.status_code == 200

    wb = load_workbook(io.BytesIO(resp.content))
    ws = wb.worksheets[0]
    headers_row = [ws.cell(row=1, column=c).value for c in range(1, ws.max_column + 1)]
    assert "Recipe Name" in headers_row
    assert "Ingredients" in headers_row
    assert "Servings" in headers_row

    ing_col = headers_row.index("Ingredients") + 1
    ing_cell = ws.cell(row=2, column=ing_col)
    assert "\n" in str(ing_cell.value)
    assert ing_cell.alignment.wrap_text is True

    srv_col = headers_row.index("Servings") + 1
    assert ws.cell(row=2, column=srv_col).value == 4
    wb.close()


def test_save_workbook_continue_later_across_two_sites_and_isolation() -> None:
    client = _make_client()
    alice_headers = _signup_headers(client, "alice@example.com")
    bob_headers = _signup_headers(client, "bob@example.com")

    # Run 1 on Supplier A -> 2 hoses -> Save workbook to Alice's account
    task1_id = _run_hose_task(
        client,
        alice_headers,
        domain="supplier-a.example",
        hoses=[
            {
                "name": "Heavy Duty Agricultural Spray Hose",
                "slug": "hose-101",
                "price": "$145.00",
                "text": "Heavy Duty Agricultural Spray Hose\nProduct Code: AG-HOSE-101\nDiameter: 19 mm\nMaterial: EPDM",
            },
            {
                "name": "PVC Agricultural Suction Hose",
                "slug": "hose-202",
                "price": "$210.00",
                "text": "PVC Agricultural Suction Hose\nProduct Code: AG-HOSE-202\nDiameter: 50 mm\nMaterial: PVC",
            },
        ],
    )
    save_resp = client.post(
        f"/api/v1/workbooks/from-task/{task1_id}",
        headers=alice_headers,
        json={"name": "Master Agricultural Hoses", "filename": "Master_Hoses.xlsx"},
    )
    assert save_resp.status_code == 201
    wb_meta = save_resp.json()
    wb_id = wb_meta["id"]
    assert wb_meta["record_count"] == 2
    assert wb_meta["domains"] == ["supplier-a.example"]

    # Bob CANNOT list, preview, download, continue into, or delete Alice's saved workbook
    assert client.get("/api/v1/workbooks", headers=bob_headers).json() == []
    assert client.get(f"/api/v1/workbooks/{wb_id}", headers=bob_headers).status_code == 404
    assert client.get(f"/api/v1/workbooks/{wb_id}/download", headers=bob_headers).status_code == 404
    assert client.delete(f"/api/v1/workbooks/{wb_id}", headers=bob_headers).status_code == 404

    bob_continue = client.post(
        "/api/v1/research/plan",
        headers=bob_headers,
        json={
            "objective": "Find agricultural hoses",
            "continue_workbook_id": wb_id,
            "initial_page": {"url": "https://supplier-b.example/", "domain": "supplier-b.example"},
        },
    )
    assert bob_continue.status_code == 404

    # Run 2: Alice continues in her saved workbook on Supplier B (1 duplicate AG-HOSE-101 + 1 new AG-HOSE-303)
    task2_id = _run_hose_task(
        client,
        alice_headers,
        domain="supplier-b.example",
        continue_workbook_id=wb_id,
        hoses=[
            {
                "name": "Heavy Duty Agricultural Spray Hose",
                "slug": "spray-101-b",
                "price": "$145.00",
                "text": "Heavy Duty Agricultural Spray Hose\nProduct Code: AG-HOSE-101\nLength: 50 m",
            },
            {
                "name": "Layflat Agricultural Irrigation Hose",
                "slug": "layflat-303",
                "price": "$98.00",
                "text": "Layflat Agricultural Irrigation Hose\nProduct Code: AG-HOSE-303\nDiameter: 75 mm\nMaterial: TPU\nLength: 100 m",
            },
        ],
    )

    # Export with save_to_account=true updates the SAME saved workbook!
    exp2 = client.get(
        f"/api/v1/research/{task2_id}/export",
        headers=alice_headers,
        params={"format": "xlsx", "save_to_account": "true"},
    )
    assert exp2.status_code == 200
    assert exp2.headers.get("x-dataloom-workbook-id") == wb_id

    # Preview saved workbook -> 3 unique records (AG-HOSE-101 deduplicated & enriched with Length 50 m!)
    preview = client.get(f"/api/v1/workbooks/{wb_id}", headers=alice_headers)
    assert preview.status_code == 200
    p_body = preview.json()
    assert p_body["workbook"]["record_count"] == 3
    assert set(p_body["workbook"]["domains"]) == {"supplier-a.example", "supplier-b.example"}
    codes = {r["data"]["product_code"] for r in p_body["records"]}
    assert codes == {"AG-HOSE-101", "AG-HOSE-202", "AG-HOSE-303"}
    hose_101 = next(r for r in p_body["records"] if r["data"]["product_code"] == "AG-HOSE-101")
    assert hose_101["data"]["length"] == "50 m"

    # Re-download saved workbook as .xlsx and as .csv
    dl_xlsx = client.get(f"/api/v1/workbooks/{wb_id}/download?format=xlsx", headers=alice_headers)
    assert dl_xlsx.status_code == 200
    wb = load_workbook(io.BytesIO(dl_xlsx.content))
    assert wb.worksheets[0].max_row == 4  # 1 header + 3 unique hoses
    wb.close()

    dl_csv = client.get(f"/api/v1/workbooks/{wb_id}/download?format=csv", headers=alice_headers)
    assert dl_csv.status_code == 200
    assert "AG-HOSE-303" in dl_csv.content.decode("utf-8-sig")

    # Deleting Alice's account cleanly wipes her saved workbook
    del_acct = client.delete("/api/v1/me", headers=alice_headers)
    assert del_acct.status_code == 200
    assert del_acct.json()["summary"]["workbooks_deleted"] == 1
