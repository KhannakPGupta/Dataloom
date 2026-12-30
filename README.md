<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg?v=2" />
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-light.svg?v=2" />
  <img alt="Dataloom — Autonomous AI Website Research & Excel Extraction in Chrome Side Panel" src="docs/assets/hero-light.svg?v=2" width="100%" />
</picture>

<br /><br />

<p>
  <a href="https://github.com/KhannakPGupta/Dataloom/releases/latest/download/dataloom-extension.zip">
    <img src="https://img.shields.io/badge/%E2%AC%87%20Download%20Chrome%20Extension-106%20KB%20Zip-A64B2A?style=for-the-badge" alt="Download Chrome Extension" />
  </a>
  <a href="https://github.com/KhannakPGupta/Dataloom/releases/latest">
    <img src="https://img.shields.io/badge/Latest%20Release-v1.0.0-261C17?style=for-the-badge" alt="Latest Release" />
  </a>
  <a href="https://dataloom-backend.onrender.com/health">
    <img src="https://img.shields.io/badge/Live%20Engine-Render%20Active-2E7D54?style=for-the-badge" alt="Live Engine Status" />
  </a>
</p>

<p>
  <img src="https://img.shields.io/badge/Chrome%20Extension-Manifest%20V3-261C17?style=flat-square&logo=googlechrome&logoColor=white" alt="Chrome Manifest V3" />
  <img src="https://img.shields.io/badge/AI-Gemini%203.5%20Flash%20Lite-A64B2A?style=flat-square&logo=googlegemini&logoColor=white" alt="Gemini 3.5 Flash Lite" />
  <img src="https://img.shields.io/badge/Engine-FastAPI%20%2B%20OpenPyXL%20%2B%20Pillow-C97954?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI + OpenPyXL + Pillow" />
  <img src="https://img.shields.io/badge/Tests-37%2F37%20Passing-2E7D54?style=flat-square&logo=pytest&logoColor=white" alt="37/37 Tests Passing" />
  <img src="https://img.shields.io/badge/Privacy-Zero%20DB%20%C2%B7%20Auto--Forget-5C463A?style=flat-square" alt="Zero Storage" />
</p>

[See the Side Panel](#-see-the-side-panel-flow) ·
[Install in 30s](#-install-in-chrome-3-steps--30-seconds) ·
[Architecture & Flowcharts](#-technical-workflow--architecture-diagrams) ·
[Why Dataloom](#-why-dataloom-stands-out) ·
[Any-Website Prompts](#-works-on-any-website-zero-hardcoding) ·
[Self-Host Free ($0)](#-repository--self-hosting)

</div>

---

> [!NOTE]
> **Why I Built This:** Inspired by watching my father spend hours manually browsing supplier catalogs and copying product specifications into Excel for his business, Dataloom turns multi-page web data entry into a single plain-English prompt. With zero hardcoded industry rules, the exact same engine works across industrial parts, recipes, research papers, events, real estate, software pricing, and any public website.

---

## See the Side Panel Flow

Every scan moves through four calm, human-controlled stages right beside the live website in Chrome's Side Panel:

<p align="center">
  <img src="docs/assets/sidepanel-flow.svg" alt="Dataloom 4-Stage Terracotta Silk Side Panel Flow: Describe Goal, Edit Columns, Live Weaving, Excel and Auto-Forget" width="100%" />
</p>

---

## Install in Chrome (3 Steps · 30 Seconds)

Works on **Chrome, Edge, Brave, Arc, and Opera** (Windows, macOS, Linux — desktop/laptop). **No GitHub account, no Python, no Node.js, and no login required.**

<table>
  <tr>
    <td width="33%" valign="top">
      <strong>STEP 01 · Download &amp; Unzip</strong><br /><br />
      Download <a href="https://github.com/KhannakPGupta/Dataloom/releases/latest/download/dataloom-extension.zip"><strong><code>dataloom-extension.zip</code></strong></a> (<code>106 KB</code>) and extract it into a folder you keep (e.g., <code>Documents\Dataloom</code>). You can safely delete the <code>.zip</code> afterward.
    </td>
    <td width="33%" valign="top">
      <strong>STEP 02 · Load Unpacked</strong><br /><br />
      Open <code>chrome://extensions</code> → turn ON <strong>Developer mode</strong> <em>(top-right)</em> → click <strong>Load unpacked</strong> → select the unzipped folder containing <code>manifest.json</code>.
    </td>
    <td width="33%" valign="top">
      <strong>STEP 03 · Pin &amp; Weave</strong><br /><br />
      Pin the terracotta <strong>Dataloom</strong> icon, visit <strong>any website</strong>, open the Side Panel, describe what to collect, approve the columns, and download your <code>.xlsx</code> sheet.
    </td>
  </tr>
</table>

> [!TIP]
> **Ready Out of the Box:** Dataloom connects automatically to the live shared Render backend (`https://dataloom-backend.onrender.com`) — no API key needed. On the very first click after the free server sleeps, allow ~15–25s while it wakes up. You can also optionally paste your own free Gemini key from [aistudio.google.com/apikey](https://aistudio.google.com/apikey) in **Settings**.

---

## How the Hybrid Blueprint Engine Works

Naive AI scrapers burn 1,000+ LLM calls on a 1,000-row catalog. Dataloom learns the site's DOM &amp; filtering rules **once** (~3–4 calls total), then switches to **12-page parallel local extraction** at **0 AI calls per row**:

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/architecture-light.svg" />
    <img alt="Dataloom 3-Phase Hybrid Blueprint Pipeline: Learn Once, 12-Page Parallel Turbo Loop, Excel + Embedded Thumbnails + Instant Wipe" src="docs/assets/architecture-light.svg" width="100%" />
  </picture>
</p>

### Key Engineering Highlights

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Self-Healing Site Blueprints</strong><br />
      Learns JSON-LD keys, specification tables, definition lists, colon-less regex lines, and URL patterns from the first sample page — automatically self-healing missing column rules if Sample #1 was sparse.
    </td>
    <td width="50%" valign="top">
      <strong>3-Layer Head-Noun Semantic Filter</strong><br />
      Strips trailing <code>fits ...</code> clauses, keeps items whose modifiers name connected parts (e.g., <em>Hydraulic Hose - Lift Cylinder</em>), strictly rejects accessories (<em>Hose Clamp</em>, <em>Tie-Rod Cylinder</em>), verifies ambiguous items in 40-item AI batches, and auto-calibrates for umbrella queries (e.g., <em>"ATV parts"</em>).
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong>Embedded Excel Thumbnails</strong><br />
      Extracts primary product images from JSON-LD, OpenGraph, and cards, fetches them in parallel via <strong>Pillow</strong>, and embeds crisp <code>84×84</code> thumbnails directly into <code>.xlsx</code> rows (switching to clickable links above 400 rows to stay lightweight).
    </td>
    <td width="50%" valign="top">
      <strong>Universal Site &amp; Pagination Resilience</strong><br />
      Handles SSR + React/AJAX SPAs (isolated background/live tabs), query/path/WordPress/AJAX pagination, 40× infinite scroll with empty-scroll stop, multi-row HTML data tables, HTTP 301/302 redirects, nested subcategory auto-upgrade, and Page-1 auto-reset.
    </td>
  </tr>
</table>

---

## Technical Workflow & Architecture Diagrams

### 1. End-to-End Hybrid Blueprint Sequence (Chrome Extension ↔ FastAPI ↔ Gemini)

```mermaid
sequenceDiagram
    actor User
    participant SP as Chrome Side Panel
    participant CS as Content Script & Worker
    participant API as Stateless FastAPI Engine
    participant AI as Google Gemini 3.5 Flash Lite

    User->>SP: Enter natural-language prompt on any website
    SP->>CS: Capture sanitized DOM snapshot (JSON-LD, tables, links, media)
    CS-->>SP: Compact PageSnapshot
    SP->>API: POST /api/v1/research/plan
    API->>AI: Call 1 - Generate ResearchPlan & Dynamic Excel Schema
    AI-->>API: Strategy, Keywords & Editable Columns
    API-->>SP: Preview Plan & Editable Columns
    User->>SP: Customize columns & click Approve & Start Weaving

    Note over CS,AI: Phase 1 — Learning & Calibration (~2-3 AI Calls Once per Site)
    CS->>API: Submit Listing Page 1 + Sample Detail Page #1
    API->>AI: Evaluate Page 1 & Synthesize SiteExtractionBlueprint
    AI-->>API: Reusable extraction rules, synonyms & exclusions
    API->>API: Self-test & refine rules against Sample #1 (auto-heal if sparse)

    Note over CS,API: Phase 2 — Parallel Turbo Loop (0 AI Calls per Row)
    loop Until all pages, subcategories, tables & borderline batches complete
        API-->>CS: batch_navigate (up to 12 URLs + listing_urls tag)
        CS->>CS: Fast-fetch 8x concurrently (auto-fallback to bg/live tab for SPAs)
        CS->>API: POST /api/v1/research/step-batch (with requested_url for redirects)
        API->>API: Blueprint extract (< 1 ms/page), merge previews & dedupe
        API-->>SP: Live count, activity status, latest item & diagnostics
    end

    User->>SP: Filter/edit rows & click Download Excel (.xlsx)
    SP->>API: GET /api/v1/research/{id}/export?format=xlsx&include_images=true&auto_forget=true
    API->>API: Parallel Pillow 84x84 thumbnails + OpenPyXL workbook -> Wipe RAM
    API-->>SP: .xlsx binary stream (X-Dataloom-Storage: none)
    SP->>User: Local file download -> Side Panel cleared cleanly
```

---

### 2. Multi-Page Extraction, Resilience & Zero-Storage Pipeline

```mermaid
flowchart TD
    START["Active Webpage (Search / Category / Homepage / Table)"] --> P1{"On Page 2+?"}
    P1 -- "Yes (?p=N or /page/N/)" --> RESET["Auto-Reset to Page 1"]
    P1 -- "No" --> SCAN["Capture Sanitized DOM, JSON-LD, Links & Tables"]
    RESET --> SCAN

    SCAN --> TYPE{"Page Type"}
    TYPE -- "Multi-Row HTML Data Table" --> TBL["Extract All Rows Directly (Shared-URL Safe)"]
    TYPE -- "Listing / Subcategory / Infinite Scroll" --> FLT["3-Layer Semantic Filter"]

    FLT --> QUE["Queue Verified Detail URLs + Previews & Thumbnails"]
    SCAN --> PAG["Discover Pagination (Query / Path / AJAX / 40x Infinite Scroll + Backup Anchors)"]
    PAG --> QUE

    QUE --> FET{"SSR Fast-Fetch (8x)"}
    FET -- "Static / SSR HTML" --> SUB{"Actually a Nested Subcategory?"}
    FET -- "Empty JS SPA Shell" --> SPA["Isolated Background / Live Chrome Tab Render"]
    SPA --> SUB

    SUB -- "Yes (Auto-Upgraded)" --> SCAN
    SUB -- "No (Detail Page)" --> EXT["Blueprint Local Extract + Multi-Sample Self-Heal"]

    EXT --> MRG["Merge Listing Preview + Detail Specs + Primary Image"]
    MRG --> DED["Deduplicate (SKU / Entity Key / dedupe_url_key + Redirect Tracking)"]
    TBL --> DED

    DED --> VAL{"Field Validation"}
    VAL -- "Value Present" --> NRM["Normalize Units, Currency, Numbers & Clickable URLs"]
    VAL -- "Not on Page" --> BLK["Leave Cell Blank (Never Fabricated)"]

    NRM --> EXP["OpenPyXL Excel (+ Embedded 84x84 Pillow Thumbnails) / CSV / JSON"]
    BLK --> EXP
    EXP --> WPE["Direct Local Download -> Instant Auto-Forget RAM Wipe"]
```

---

### 3. 3-Layer Head-Noun Semantic Filtering Flowchart

```mermaid
flowchart LR
    LINK["Candidate Product Link (Title + URL + Snippet)"] --> STRIP["Strip Trailing Compatibility Clause ('fits ...' / 'compatible with ...')"]
    STRIP --> L1{"Layer 1: Head-Noun Exclusion Check"}

    L1 -- "Excluded Accessory Head Noun (e.g. 'Hose Clamp', 'Tie-Rod Cylinder', 'Hydraulic Tube')" --> DROP["Skip Noise (0 AI Calls)"]
    L1 -- "Passes (Modifiers Before Target Noun Kept, e.g. 'Cylinder Rod Hydraulic Hose')" --> L2{"Layer 2: Keyword / Synonym Match"}

    L2 -- "Clear Match or Learned Synonym" --> KEEP["Queue Detail Page (0 AI Calls)"]
    L2 -- "Ambiguous / Short-Named Item (e.g. 'Lift Cylinder Hose', 'Multi-Power Hose')" --> L3["Layer 3: Batched Borderline AI Verifier (40 Items / Call)"]

    L3 -- "Confirmed Match" --> KEEP
    L3 -- "Not Target Entity (e.g. 'Radiator Hose', 'A/C Hose')" --> DROP
```

---

## Why Dataloom Stands Out

| Capability | Manual Copy-Paste | Naive AI Scrapers | **Dataloom (Hybrid Blueprint)** |
| :--- | :--- | :--- | :--- |
| **1,000-Item Catalog** | Hours of clicking | 1,000+ AI calls · hits quota | **~4 AI calls total** + 12-page batches |
| **Bot-Protected / JS Sites** | Works manually | Cloud server IPs blocked (`403`) | Runs in **your Chrome session** + SPA tabs |
| **Accessory Noise Filtering** | Manual sorting | Mixes in related parts | **3-layer head-noun & semantic filter** |
| **Images in Excel** | Save & insert manually | Text URLs only | **Embedded `84×84` thumbnails** in `.xlsx` |
| **Missing Spec Honesty** | Manual verification | Often hallucinates guesses | **Strictly blank** — never fabricated |
| **Privacy & Cost** | Local · Free | Cloud DB · Paid subscriptions | **Zero Storage · Auto-Forget · `$0`** |

---

## Works on Any Website (Zero Hardcoding)

Open any website and describe what you want in plain English — Dataloom builds a fresh research plan and Excel schema every time:

| Domain | Example Prompt | Auto-Generated Excel Columns |
| :--- | :--- | :--- |
| **Industrial & Auto Parts** | *"Find all hydraulic hoses and collect names, item numbers, OEMs, hose size, NPT, length, PSI, prices, images, and URLs."* | Product Name, Item No., OEM Numbers, Hose Size, NPT, Length, PSI, Price, Image, Product URL |
| **Recipes & Food Blogs** | *"Find all paneer recipes with ingredients, quantities, cooking time, servings, and instructions."* | Recipe Name, Ingredients, Quantities, Cook Time, Servings, Instructions, Source URL |
| **Events & Conferences** | *"Find all upcoming events with titles, dates, venues, speakers, and registration links."* | Event Title, Date, Venue, Speakers, Registration Link, Source URL |
| **Software & SaaS Pricing** | *"Compare all software tools listed on this site with names, categories, key features, and pricing."* | Tool Name, Category, Key Features, Pricing, Source URL |
| **Research & Publications** | *"Collect all papers on transformers with titles, authors, publication dates, abstracts, and links."* | Title, Authors, Date, Abstract, Source URL |
| **Real Estate & Directories** | *"Gather all available commercial listings with location, area, price, photos, and listing links."* | Title, Location, Area, Price, Image, Listing URL |

---

## Built-In Safety & Responsible Browsing

> [!IMPORTANT]
> Dataloom is engineered strictly for transparent, user-controlled research:
> - **Zero Storage by Design:** No accounts, no database, no saved prompts or datasets — RAM is wiped on download or idle TTL.
> - **Per-Origin Permission Only:** Requests Chrome access solely for the site you choose — never reads unrelated tabs or history.
> - **Respects All Access Gates:** Pauses immediately if a page presents a CAPTCHA, login wall, paywall, or rate limit — never bypasses protections.
> - **Read-Only Guardrail:** Blocks mutating actions (*Buy Now, Checkout, Place Order, Add to Cart, Delete Account*).
> - **Full Human Control:** Edit columns before scanning, Pause / Resume / Stop / Retry Failed anytime, and filter, edit, or delete rows before exporting.

---

## Repository & Self-Hosting

<details>
<summary><strong>Repository Structure</strong></summary>

```text
Dataloom/
├── backend/                               # Stateless Python FastAPI engine (zero database)
│   ├── app/
│   │   ├── main.py                        # FastAPI app, CORS, /health & per-IP rate limiter
│   │   ├── config.py                      # Typed settings (Gemini 3.5 Flash Lite / Mock Mode)
│   │   ├── rate_limit.py                  # Sliding-window in-memory rate limiter
│   │   ├── models/research.py             # Domain-agnostic plans, schemas, snapshots & batch DTOs
│   │   ├── engine/
│   │   │   ├── llm_client.py              # Structured Gemini outputs, borderline verifier & Mock Mode
│   │   │   ├── blueprint.py               # Head-noun semantic filter, blueprint extractor & self-refiner
│   │   │   ├── normalizer.py              # canonicalize_url, dedupe_url_key, merging & entity dedupe
│   │   │   └── orchestrator.py            # Multi-page planner, self-healing batch loop & RAM session store
│   │   ├── export/exporters.py            # OpenPyXL .xlsx (embedded Pillow thumbnails), CSV & JSON
│   │   └── routers/research_router.py     # REST endpoints (/plan, /start, /step, /step-batch, /export)
│   ├── tests/                             # 37 automated tests (200-part <=4 AI calls, 2,000-row .xlsx, redirects, tables)
│   ├── .python-version                    # Pinned Python 3.13.5 for Render prebuilt wheels
│   └── requirements.txt                   # FastAPI, Uvicorn, google-genai, OpenPyXL, Pillow, httpx, pytest
├── extension/                             # Chrome Manifest V3 Side Panel Extension (106 KB zip)
│   ├── public/
│   │   ├── manifest.json                  # MV3 manifest (sidePanel, downloads, optional_host_permissions)
│   │   └── icons/                         # Over-Under Weave Terracotta Silk extension icons (16/48/128px)
│   ├── scripts/
│   │   ├── build-scripts.mjs              # esbuild bundler for background.js & content.js
│   │   └── package-zip.mjs                # 1-command release packager (`npm run package`)
│   └── src/
│       ├── background/service_worker.ts   # 12-page batch loop, AJAX DOM-change polling & bg-tab isolation
│       ├── content/content_script.ts      # Sanitized DOM/JSON-LD/table/image distiller & adaptive fast-fetch
│       ├── shared/                        # Typed API client with retries & Chrome message contracts
│       └── sidepanel/                     # Terracotta Silk React + TypeScript + Tailwind UI
│           ├── App.tsx                    # Prompt flow, live status, settings & safe export lifecycle
│           └── components/                # DataloomLogo, PlanPreview, ProgressView, ResultsExportView
├── docs/
│   ├── assets/                            # Adaptive light/dark custom SVG banners & diagrams
│   └── gemini-setup.md                    # Google AI Studio Free Tier key setup guide
├── demo-sites/                            # Two local multi-page HTML test catalogs (Hoses & Recipes)
└── render.yaml                            # 1-click $0 Render Free Tier deployment blueprint
```

</details>

<details>
<summary><strong>Deploy Your Own Instance for $0 (Render + Custom Extension Zip)</strong></summary>

### 1. Deploy Stateless Backend on Render ($0 Free Tier)
1. Get a free Gemini API key (no credit card required) at [aistudio.google.com/apikey](https://aistudio.google.com/apikey) — see [docs/gemini-setup.md](docs/gemini-setup.md).
2. Open [Render Blueprints](https://dashboard.render.com/blueprints) → **New Blueprint Instance** → connect your fork of this repo (`render.yaml` configures Python `3.13.5` on the Free plan automatically).
3. Add your `GEMINI_API_KEY` and click **Deploy Blueprint**. Copy your service URL (e.g., `https://dataloom-backend.onrender.com`).

### 2. Package Your Own Shareable `dataloom-extension.zip`

```powershell
cd extension
npm install
$env:VITE_API_BASE_URL="https://your-service-name.onrender.com"
npm run package
```

Upload `extension/dataloom-extension.zip` to a **GitHub Release** — your direct download URL automatically becomes `https://github.com/<user>/<repo>/releases/latest/download/dataloom-extension.zip`.

</details>

<details>
<summary><strong>Local Development & Automated Testing (37 Tests)</strong></summary>

### 1. Backend API (`http://127.0.0.1:8000`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Run all 37 automated tests
pytest -v

# Start server (offline Dev Mock Mode by default; add GEMINI_API_KEY in .env for live Gemini)
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Chrome Extension Local Build

```powershell
cd extension
npm install
npm run build
```

Load `Dataloom/extension/dist` in `chrome://extensions` (**Developer mode** → **Load unpacked**).

### 3. Local Multi-Page Demo Sites

```powershell
cd demo-sites
python -m http.server 8080 --bind 127.0.0.1
```

Visit `http://127.0.0.1:8080` in Chrome to test both **AgriFlow Industrial Supply** (agricultural hoses) and **SpiceBench Recipes** (paneer recipes) through the exact same general-purpose engine.

</details>
