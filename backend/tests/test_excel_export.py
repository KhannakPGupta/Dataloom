"""Tests for Excel (.xlsx), CSV, JSON exports and zero-storage auto-forget behavior."""

import io
import json
import time

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.config import Settings
from app.export.exporters import build_xlsx_bytes
from app.main import create_app
from app.models.research import ColumnSchema, DatasetSchema, ExtractedRecord


def _make_client() -> TestClient:
    settings = Settings(_env_file=None, llm_provider="mock")
    return TestClient(create_app(settings))


def _run_hose_task(
    client: TestClient,
    *,
    domain: str,
    hoses: list[dict],
) -> str:
    plan_payload = {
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

    plan_resp = client.post("/api/v1/research/plan", json=plan_payload)
    assert plan_resp.status_code == 201
    task_id = plan_resp.json()["id"]

    start_resp = client.post(f"/api/v1/research/{task_id}/start")
    assert start_resp.status_code == 200

    for h in hoses:
        step = client.post(
            f"/api/v1/research/{task_id}/step",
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


def test_excel_csv_json_export_formatting_and_zero_storage_wipe() -> None:
    client = _make_client()

    task_id = _run_hose_task(
        client,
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
        params={"format": "xlsx", "filename": "Agricultural Hoses Research"},
    )
    assert xlsx_resp.status_code == 200
    assert (
        xlsx_resp.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert (
        'filename="Agricultural_Hoses_Research.xlsx"'
        in xlsx_resp.headers["content-disposition"]
    )
    assert xlsx_resp.headers["x-dataloom-storage"] == "none"

    wb = load_workbook(io.BytesIO(xlsx_resp.content))
    assert "Research Summary" in wb.sheetnames
    data_ws = wb.worksheets[0]
    assert data_ws.freeze_panes == "A2"
    assert data_ws.auto_filter.ref is not None

    headers_row = [
        data_ws.cell(row=1, column=c).value for c in range(1, data_ws.max_column + 1)
    ]
    assert "Product Name" in headers_row
    assert "Product Code" in headers_row
    assert "Length" in headers_row
    assert "Source URL" in headers_row
    assert data_ws.max_row == 3  # 1 header + 2 rows

    url_col = headers_row.index("Source URL") + 1
    link_cell = data_ws.cell(row=2, column=url_col)
    assert link_cell.hyperlink is not None
    assert link_cell.hyperlink.target == "https://supplier-a.example/p/hose-101"

    len_col = headers_row.index("Length") + 1
    assert data_ws.cell(row=3, column=len_col).value is None  # Never fabricated
    assert data_ws.column_dimensions["A"].width >= 14
    wb.close()

    # 2. Export CSV & JSON
    csv_resp = client.get(f"/api/v1/research/{task_id}/export?format=csv")
    assert csv_resp.status_code == 200
    csv_text = csv_resp.content.decode("utf-8-sig")
    assert "AG-HOSE-101" in csv_text and "AG-HOSE-202" in csv_text

    json_resp = client.get(
        f"/api/v1/research/{task_id}/export?format=json&auto_forget=true"
    )
    assert json_resp.status_code == 200
    assert json_resp.headers["x-dataloom-forgotten"] == "true"
    json_body = json.loads(json_resp.text)
    assert json_body["record_count"] == 2

    # 3. Verify zero-storage wipe: task is completely gone from memory!
    assert client.get(f"/api/v1/research/{task_id}").status_code == 404


def test_excel_export_formatting_for_paneer_recipes_multiline_and_numbers() -> None:
    client = _make_client()

    plan = client.post(
        "/api/v1/research/plan",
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
    client.post(f"/api/v1/research/{task_id}/start")
    client.post(
        f"/api/v1/research/{task_id}/step",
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

    resp = client.get(f"/api/v1/research/{task_id}/export?format=xlsx")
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

    # Manual forget endpoint also wipes session immediately
    assert client.delete(f"/api/v1/research/{task_id}").status_code == 204
    assert client.get(f"/api/v1/research/{task_id}").status_code == 404


def test_streaming_xlsx_handles_2000_rows_fast_with_hyperlinks_and_filters() -> None:
    """Verify write_only streaming mode cleanly builds a 2,000-row workbook with full formatting."""
    schema = DatasetSchema(
        dataset_name="PartsASAP_Hydraulic_Hoses",
        primary_sheet="Parts",
        columns=[
            ColumnSchema(key="product_name", label="Product Name", type="text", sheet_name="Parts"),
            ColumnSchema(key="product_code", label="Product Code", type="text", sheet_name="Parts"),
            ColumnSchema(key="diameter", label="Diameter", type="text", sheet_name="Parts"),
            ColumnSchema(key="pressure", label="Pressure Rating", type="text", sheet_name="Parts"),
            ColumnSchema(key="length", label="Length", type="text", sheet_name="Parts"),
            ColumnSchema(key="price", label="Price", type="currency", sheet_name="Parts"),
            ColumnSchema(key="source_url", label="Source URL", type="url", sheet_name="Parts"),
        ],
    )

    records = [
        ExtractedRecord(
            id=f"rec-{i}",
            sheet_name="Parts",
            entity_key=f"code:part-{i:05d}",
            data={
                "product_name": f"Hydraulic Agricultural Hose #{i:05d}",
                "product_code": f"PART-{i:05d}",
                "diameter": f"{12 + (i % 6) * 4} mm",
                "pressure": f"{2500 + (i % 4) * 500} PSI",
                "length": None if i % 5 == 0 else f"{25 + (i % 3) * 25} ft",
                "price": f"${39 + (i % 120)}.95",
                "source_url": f"https://parts-site.example/p/part-{i:05d}",
            },
            source_urls=[f"https://parts-site.example/p/part-{i:05d}"],
        )
        for i in range(1, 2001)
    ]

    t0 = time.perf_counter()
    xlsx_bytes = build_xlsx_bytes(
        schema=schema,
        records=records,
        summary_meta={
            "objective": "Find all hydraulic hoses",
            "domain": "parts-site.example",
            "pages_visited": 2050,
            "pages_skipped": 40,
            "ai_calls_used": 4,
            "blueprint_hits": 2048,
            "ai_provider": "gemini",
        },
    )
    elapsed = time.perf_counter() - t0
    assert elapsed < 30.0, f"2,000-row streaming export took too long ({elapsed:.2f}s)"
    assert len(xlsx_bytes) > 50_000

    wb = load_workbook(io.BytesIO(xlsx_bytes))
    assert "Parts" in wb.sheetnames
    assert "Research Summary" in wb.sheetnames
    ws = wb["Parts"]
    assert ws.max_row == 2001  # 1 header + 2,000 unique parts
    assert ws.freeze_panes == "A2"
    assert ws.auto_filter.ref == "A1:G2001"
    assert ws.cell(row=1, column=1).value == "Product Name"
    assert ws.cell(row=2, column=2).value == "PART-00001"
    assert ws.cell(row=2, column=7).hyperlink is not None
    assert ws.cell(row=2, column=7).hyperlink.target == "https://parts-site.example/p/part-00001"
    # Row 6 corresponds to i=5 -> Length was None -> stays blank!
    assert ws.cell(row=6, column=5).value is None
    assert ws.cell(row=2001, column=2).value == "PART-02000"
    wb.close()


def test_excel_export_still_includes_rows_when_primary_sheet_differs_from_default_column_sheet() -> None:
    """Regression test: Gemini may set primary_sheet='Hydraulic Hoses' while columns default to 'Results'."""
    schema = DatasetSchema(
        dataset_name="Hydraulic Hoses",
        primary_sheet="Hydraulic Hoses",
        columns=[
            # Notice sheet_name defaults to "Results" even though primary_sheet is "Hydraulic Hoses"!
            ColumnSchema(key="product_name", label="Product Name", type="text"),
            ColumnSchema(key="price", label="Price", type="currency"),
            ColumnSchema(key="source_url", label="Source URL", type="url"),
        ],
    )
    records = [
        ExtractedRecord(
            id="r1",
            sheet_name="Hydraulic Hoses",
            entity_key="name:hose-1",
            data={
                "product_name": "Hydraulic Hose 96in",
                "price": "$38.99",
                "source_url": "https://partsasap.com/hose-96",
            },
            source_urls=["https://partsasap.com/hose-96"],
        )
    ]

    xlsx_bytes = build_xlsx_bytes(schema=schema, records=records)
    wb = load_workbook(io.BytesIO(xlsx_bytes))
    ws = wb.worksheets[0]
    assert ws.max_row == 2  # Header + 1 data row (NOT header-only!)
    assert ws.cell(row=2, column=1).value == "Hydraulic Hose 96in"
    assert ws.cell(row=2, column=2).value == "$38.99"
    wb.close()


def test_excel_embeds_component_thumbnails_and_falls_back_cleanly_on_failed_fetch() -> None:
    """Verify embedded JPEG thumbnails land in Column A with tall rows and graceful URL fallback."""
    from PIL import Image as PILImage

    # Generate an in-memory 240x180 PNG to verify Pillow resizing & Excel embedding offline
    buf = io.BytesIO()
    PILImage.new("RGBA", (240, 180), (166, 75, 42, 255)).save(buf, format="PNG")
    sample_png = buf.getvalue()

    def _fake_fetcher(url: str) -> bytes | None:
        if "hose-1.jpg" in url:
            return sample_png
        return None  # Simulate broken/blocked image on row 2

    schema = DatasetSchema(
        dataset_name="Hydraulic_Hoses_With_Images",
        primary_sheet="Hydraulic Hoses",
        columns=[
            ColumnSchema(key="product_name", label="Product Name", type="text", sheet_name="Hydraulic Hoses"),
            ColumnSchema(key="price", label="Price", type="currency", sheet_name="Hydraulic Hoses"),
            ColumnSchema(key="source_url", label="Source URL", type="url", sheet_name="Hydraulic Hoses"),
        ],
    )
    records = [
        ExtractedRecord(
            id="img-1",
            sheet_name="Hydraulic Hoses",
            entity_key="code:118270",
            image_url="https://cdn.partsasap.example/hose-1.jpg",
            data={
                "product_name": 'Hydraulic Hose 96" x 1/2"',
                "price": "$38.99",
                "source_url": "https://partsasap.example/hose-1",
            },
            source_urls=["https://partsasap.example/hose-1"],
        ),
        ExtractedRecord(
            id="img-2",
            sheet_name="Hydraulic Hoses",
            entity_key="code:118271",
            image_url="https://cdn.partsasap.example/broken.jpg",
            data={
                "product_name": 'Hydraulic Hose 60" x 1/2"',
                "price": "$22.19",
                "source_url": "https://partsasap.example/hose-2",
            },
            source_urls=["https://partsasap.example/hose-2"],
        ),
    ]

    xlsx_bytes = build_xlsx_bytes(
        schema=schema,
        records=records,
        include_images=True,
        image_fetcher=_fake_fetcher,
    )
    wb = load_workbook(io.BytesIO(xlsx_bytes))
    ws = wb["Hydraulic Hoses"]

    # Column A should be "Image", Column B "Product Name"
    assert ws.cell(row=1, column=1).value == "Image"
    assert ws.cell(row=1, column=2).value == "Product Name"
    assert ws.cell(row=2, column=2).value == 'Hydraulic Hose 96" x 1/2"'

    # Row 2 has an embedded image thumbnail and increased row height
    assert len(ws._images) == 1
    assert ws._images[0].width <= 84
    assert ws._images[0].height <= 84
    assert ws.row_dimensions[2].height >= 74

    # Row 3 had a failed image fetch -> graceful clickable hyperlink fallback
    assert ws.cell(row=3, column=1).hyperlink is not None
    assert ws.cell(row=3, column=1).hyperlink.target == "https://cdn.partsasap.example/broken.jpg"
    wb.close()


