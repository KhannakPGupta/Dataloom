"""Real-HTML end-to-end MVP Acceptance Tests (Test A: Agricultural Hoses, Test B: Paneer Recipes).

Parses the actual multi-page HTML files in `demo-sites/` through a lightweight
DOM snapshotter mirroring Dataloom's Chrome content script, drives the live
FastAPI research loop strictly via returned `NextAction`s, exports real `.xlsx`
workbooks, and verifies them with `openpyxl`.
"""

from html.parser import HTMLParser
import io
from pathlib import Path
from urllib.parse import urljoin, urlparse

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.config import Settings
from app.main import create_app

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEMO_SITES_DIR = REPO_ROOT / "demo-sites"


class _DemoPageDistiller(HTMLParser):
    """Minimal HTML distiller matching the structure produced by extension/content_script.ts."""

    def __init__(self, base_url: str) -> None:
        super().__init__()
        self.base_url = base_url
        self.title = ""
        self._in_title = False
        self._section_stack: list[str] = ["main"]
        self.search_inputs: list[dict] = []
        self.candidate_links: list[dict] = []
        self.pagination_controls: list[dict] = []
        self.structured_blocks: list[dict[str, str]] = []
        self._text_parts: list[str] = []

        self._in_a = False
        self._a_href = ""
        self._a_rel = ""
        self._a_text: list[str] = []
        self._a_section = "main"

        self._in_article = False
        self._article_text: list[str] = []
        self._article_links: list[int] = []

        self._in_dt = False
        self._in_dd = False
        self._cur_dt = ""
        self._cur_dd = ""

        self._in_th = False
        self._in_td = False
        self._cur_th = ""
        self._cur_td = ""

        self._handle_n = 0

    def _next_handle(self) -> str:
        self._handle_n += 1
        return f"dl-{self._handle_n}"

    def _current_section(self) -> str:
        for s in reversed(self._section_stack):
            if s in ("sidebar", "footer", "nav", "header"):
                return s
        return "main"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        t = tag.lower()

        if t == "title":
            self._in_title = True
        elif t == "aside":
            self._section_stack.append("sidebar")
        elif t == "header":
            self._section_stack.append("header")
        elif t == "nav":
            self._section_stack.append("nav")
        elif t == "footer":
            self._section_stack.append("footer")
        elif t == "main":
            self._section_stack.append("main")
        elif t == "article":
            self._in_article = True
            self._article_text = []
            self._article_links = []
        elif t == "input" and attr_map.get("type", "").lower() in ("search", "text"):
            self.search_inputs.append(
                {
                    "handle": self._next_handle(),
                    "tag": "input",
                    "input_type": attr_map.get("type", "search"),
                    "placeholder": attr_map.get("placeholder", ""),
                    "aria_label": attr_map.get("aria-label", ""),
                    "section": self._current_section(),
                }
            )
        elif t == "a" and attr_map.get("href"):
            self._in_a = True
            self._a_href = urljoin(self.base_url, attr_map["href"])
            self._a_rel = attr_map.get("rel", "").lower()
            self._a_text = []
            self._a_section = self._current_section()
        elif t == "dt":
            self._in_dt = True
            self._cur_dt = ""
        elif t == "dd":
            self._in_dd = True
            self._cur_dd = ""
        elif t == "th":
            self._in_th = True
            self._cur_th = ""
        elif t == "td":
            self._in_td = True
            self._cur_td = ""
        elif t in ("h1", "h2", "h3", "p", "li"):
            self._text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = False
        elif t in ("aside", "header", "nav", "footer", "main"):
            if len(self._section_stack) > 1:
                self._section_stack.pop()
        elif t == "a" and self._in_a:
            self._in_a = False
            label = " ".join("".join(self._a_text).split())
            if self._a_rel == "next" or "next" in label.lower():
                self.pagination_controls.append(
                    {
                        "handle": self._next_handle(),
                        "tag": "a",
                        "role": "pagination",
                        "text": label,
                        "href": self._a_href,
                        "section": self._a_section,
                    }
                )
            else:
                idx = len(self.candidate_links)
                self.candidate_links.append(
                    {
                        "handle": self._next_handle(),
                        "tag": "a",
                        "role": "link",
                        "text": label,
                        "href": self._a_href,
                        "section": self._a_section,
                        "snippet": "",
                    }
                )
                if self._in_article:
                    self._article_links.append(idx)
        elif t == "article" and self._in_article:
            self._in_article = False
            snippet = " ".join("".join(self._article_text).split())
            for idx in self._article_links:
                self.candidate_links[idx]["snippet"] = snippet
        elif t == "dt":
            self._in_dt = False
        elif t == "dd":
            self._in_dd = False
            if self._cur_dt.strip() and self._cur_dd.strip():
                self.structured_blocks.append(
                    {self._cur_dt.strip(): self._cur_dd.strip()}
                )
        elif t == "th":
            self._in_th = False
        elif t == "td":
            self._in_td = False
            if self._cur_th.strip() and self._cur_td.strip():
                self.structured_blocks.append(
                    {self._cur_th.strip(): self._cur_td.strip()}
                )
        elif t in ("h1", "h2", "h3", "p", "li"):
            self._text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        if self._in_a:
            self._a_text.append(data)
        if self._in_article:
            self._article_text.append(data)
        if self._in_dt:
            self._cur_dt += data
        if self._in_dd:
            self._cur_dd += data
        if self._in_th:
            self._cur_th += data
        if self._in_td:
            self._cur_td += data
        if self._current_section() == "main":
            self._text_parts.append(data)


def _snapshot_from_demo_url(url: str) -> dict:
    parsed = urlparse(url)
    rel_path = parsed.path.lstrip("/")
    html_file = DEMO_SITES_DIR / rel_path
    html_text = html_file.read_text(encoding="utf-8")

    distiller = _DemoPageDistiller(base_url=url)
    distiller.feed(html_text)

    if "search" in rel_path:
        page_hint = "listing"
    elif rel_path.endswith("index.html"):
        page_hint = "home"
    else:
        page_hint = "detail"

    main_text = "\n".join(
        line.strip()
        for line in "".join(distiller._text_parts).splitlines()
        if line.strip()
    )

    return {
        "url": url,
        "domain": parsed.hostname or "demo.local",
        "title": distiller.title.strip(),
        "page_hint": page_hint,
        "search_inputs": distiller.search_inputs,
        "candidate_links": distiller.candidate_links,
        "pagination_controls": distiller.pagination_controls,
        "structured_blocks": distiller.structured_blocks,
        "main_text": main_text,
    }


def _drive_full_site_research(
    client: TestClient,
    headers: dict[str, str],
    *,
    start_url: str,
    search_results_url: str,
    objective: str,
) -> tuple[dict, bytes]:
    initial_snap = _snapshot_from_demo_url(start_url)
    plan_resp = client.post(
        "/api/v1/research/plan",
        headers=headers,
        json={"objective": objective, "initial_page": initial_snap},
    )
    assert plan_resp.status_code == 201
    task_id = plan_resp.json()["id"]

    step_resp = client.post(f"/api/v1/research/{task_id}/start", headers=headers)
    assert step_resp.status_code == 200
    data = step_resp.json()

    guard = 0
    while data["next_action"]["action_type"] not in ("finish", "pause_for_user"):
        guard += 1
        assert guard <= 20, "Loop exceeded expected demo site pages"
        action = data["next_action"]
        if action["action_type"] == "search":
            next_snap = _snapshot_from_demo_url(search_results_url)
        else:
            next_snap = _snapshot_from_demo_url(action["target_url"])

        step_resp = client.post(
            f"/api/v1/research/{task_id}/step",
            headers=headers,
            json={"page": next_snap},
        )
        assert step_resp.status_code == 200
        data = step_resp.json()

    export_resp = client.get(
        f"/api/v1/research/{task_id}/export",
        headers=headers,
        params={"format": "xlsx", "save_to_account": "true"},
    )
    assert export_resp.status_code == 200
    return data["task"], export_resp.content


def test_mvp_acceptance_both_real_html_demo_sites_through_same_engine() -> None:
    """Proves Test A (Agricultural Hoses) and Test B (Paneer Recipes) on real HTML files."""
    settings = Settings(
        _env_file=None,
        database_url="sqlite:///:memory:",
        jwt_secret_key="mvp-real-html-acceptance-test-secret-32-bytes",
        llm_provider="mock",
    )
    client = TestClient(create_app(settings))
    signup = client.post(
        "/api/v1/auth/signup",
        json={"email": "mvp@example.com", "password": "Password123!"},
    )
    assert signup.status_code == 201
    headers = {"Authorization": f"Bearer {signup.json()['access_token']}"}

    # --- TEST A: Industrial Supplier Site (Agricultural Hoses) ---
    task_a, xlsx_a = _drive_full_site_research(
        client,
        headers,
        start_url="http://demo.local/supplier/index.html",
        search_results_url="http://demo.local/supplier/search.html",
        objective=(
            "Find all agricultural hoses on this website and collect their product names, "
            "product codes, diameters, materials, pressure ratings, lengths, and prices."
        ),
    )
    assert task_a["status"] == "completed"
    assert task_a["stats"]["pages_skipped"] >= 1  # Lawn sprinkler skipped!
    assert len(task_a["records"]) == 3  # 3 unique hoses; promo duplicate merged cleanly!

    wb_a = load_workbook(io.BytesIO(xlsx_a))
    ws_a = wb_a.worksheets[0]
    headers_a = [ws_a.cell(row=1, column=c).value for c in range(1, ws_a.max_column + 1)]
    assert "Product Name" in headers_a
    assert "Product Code" in headers_a
    assert "Pressure Rating" in headers_a
    assert ws_a.max_row == 4  # 1 header + 3 unique hoses
    assert ws_a.freeze_panes == "A2"

    # Verify Hose 101 merged $145.00 from listing page + specs from detail page
    code_idx = headers_a.index("Product Code") + 1
    price_idx = headers_a.index("Price") + 1
    len_idx = headers_a.index("Length") + 1
    rows_a = {
        ws_a.cell(row=r, column=code_idx).value: {
            "price": ws_a.cell(row=r, column=price_idx).value,
            "length": ws_a.cell(row=r, column=len_idx).value,
        }
        for r in range(2, ws_a.max_row + 1)
    }
    assert set(rows_a.keys()) == {"AG-HOSE-101", "AG-HOSE-202", "AG-HOSE-303"}
    assert rows_a["AG-HOSE-101"]["price"] == "$145.00"
    assert rows_a["AG-HOSE-202"]["length"] is None  # Unavailable -> kept blank!
    wb_a.close()

    # --- TEST B: Recipe Website (Paneer Recipes) via EXACT SAME ENGINE ---
    task_b, xlsx_b = _drive_full_site_research(
        client,
        headers,
        start_url="http://demo.local/recipes/index.html",
        search_results_url="http://demo.local/recipes/search.html",
        objective=(
            "Find all recipes containing paneer on this website. "
            "Collect recipe names, ingredients, quantities, cooking time, servings, and instructions."
        ),
    )
    assert task_b["status"] == "completed"
    assert task_b["stats"]["pages_skipped"] >= 2  # Butter chicken + sidebar ad skipped!
    assert len(task_b["records"]) == 2  # Palak Paneer & Matar Paneer

    wb_b = load_workbook(io.BytesIO(xlsx_b))
    ws_b = wb_b.worksheets[0]
    headers_b = [ws_b.cell(row=1, column=c).value for c in range(1, ws_b.max_column + 1)]
    assert "Recipe Name" in headers_b
    assert "Ingredients" in headers_b
    assert "Servings" in headers_b
    assert "Product Code" not in headers_b  # Completely different dynamic schema!
    assert ws_b.max_row == 3  # 1 header + 2 paneer recipes
    wb_b.close()

    # Both saved workbooks appear cleanly in the user's account
    wbs = client.get("/api/v1/workbooks", headers=headers).json()
    assert len(wbs) == 2
