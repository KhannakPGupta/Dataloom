<div align="center">

<br />

<img src="extension/public/icons/icon128.png" width="76" height="76" alt="Dataloom Over-Under Weave Logo" />

# Dataloom

### Gather Scattered Pages Into One Quiet Sheet.

**Autonomous AI Website Research & Formatted Excel Extraction — Right Inside Your Chrome Side Panel.**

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
  <img src="https://img.shields.io/badge/Backend-FastAPI%20%2B%20OpenPyXL%20%2B%20Pillow-C97954?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI + OpenPyXL + Pillow" />
  <img src="https://img.shields.io/badge/Tests-37%2F37%20Passing-2E7D54?style=flat-square&logo=pytest&logoColor=white" alt="37/37 Automated Tests Passing" />
  <img src="https://img.shields.io/badge/Privacy-Zero%20DB%20%C2%B7%20Auto--Forget-5C463A?style=flat-square" alt="Zero Storage" />
</p>

[Install in 30 Seconds](#-install--use-in-chrome-3-steps--30-seconds) ·
[Core Capabilities](#-core-capabilities) ·
[Visual Workflows](#-how-dataloom-works-visual-workflows) ·
[Why Dataloom](#-why-dataloom-stands-out) ·
[Any-Website Prompts](#-works-on-any-website-zero-hardcoding) ·
[Self-Host Free ($0)](#-deploy-your-own-instance-for-0)

</div>

---

> [!NOTE]
> **Origin Story:** Inspired by watching my father spend hours manually browsing supplier catalogs and copying product specifications into spreadsheets for his business, Dataloom automates repetitive multi-page data entry down to a single plain-English prompt. Because it contains zero hardcoded industry rules, the exact same engine works seamlessly across industrial sourcing, recipes, research papers, events, real estate, software comparisons, and any public website.

---

## At a Glance

<div align="center">

| Extension Size | AI Calls per 1,000 Rows | Batch Speed | Storage & Login | Automated Tests | Cost |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **`106 KB`** | **`~4 Calls`** | **`12-Page` Batches (8×)** | **`Zero` (Auto-Forget)** | **`37 / 37`** | **`$0`** |

</div>

---

## Install & Use in Chrome (3 Steps · 30 Seconds)

Works on **Chrome, Edge, Brave, Arc, and Opera** (Windows, macOS, Linux — desktop/laptop). **No GitHub account, no Python, no Node.js, and no login required.**

| Step | Action | What You Do |
| :---: | :--- | :--- |
| **1** | **Download & Unzip** | Click [**Download `dataloom-extension.zip` (106 KB)**](https://github.com/KhannakPGupta/Dataloom/releases/latest/download/dataloom-extension.zip) *(or grab it from [**Releases**](https://github.com/KhannakPGupta/Dataloom/releases/latest))*, then extract the zip into a folder you keep (e.g., `Documents\Dataloom`). You can delete the `.zip` file afterward. |
| **2** | **Load in Chrome** | Open **`chrome://extensions`** → turn ON **Developer mode** *(top-right switch)* → click **Load unpacked** → select the unzipped folder containing `manifest.json`. |
| **3** | **Research & Export** | Pin the terracotta **Dataloom** icon, visit **any website**, open the **Side Panel**, type what you want to collect, approve the generated columns, and click **Download Excel (`.xlsx`)**. |

> [!TIP]
> **Ready Out of the Box:** Dataloom connects automatically to the shared free-tier backend (`https://dataloom-backend.onrender.com`) — no API key setup needed. On the first click after the free server sleeps, allow ~15–25 seconds while it wakes up. If the shared free quota is ever busy, open the **Settings gear** in the Side Panel to optionally paste your own free Gemini key from [aistudio.google.com/apikey](https://aistudio.google.com/apikey).

### Inside the Terracotta Silk Side Panel — From Prompt to Spreadsheet

```mermaid
flowchart LR
    S1["1. Open Any Website"] --> S2["2. Type Plain-English Prompt"]
    S2 --> S3["3. Review Plan & Edit Columns"]
    S3 --> S4["4. Live 12-Page Parallel Weaving"]
    S4 --> S5["5. Filter, Preview & Edit Rows"]
    S5 --> S6["6. Download Excel (.xlsx + Images)"]
    S6 --> S7["7. Instant Auto-Forget Wipe"]
```

---

## Core Capabilities

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>Hybrid "Learn Once, Extract 1,000s" Blueprint</h3>
      <p>Instead of calling an LLM on every page, Gemini analyzes the first listing and sample detail page once (~3–4 calls total) to synthesize a deterministic <strong>SiteExtractionBlueprint</strong> (JSON-LD keys, spec tables, definition lists, colon-less regex rules, and URL patterns). Early sparse samples automatically trigger <strong>multi-sample blueprint self-healing</strong> so missing columns are learned on the fly and reused across 1,000s of pages at <strong>0 AI calls per row</strong>.</p>
    </td>
    <td width="50%" valign="top">
      <h3>3-Layer Head-Noun Semantic Filtering</h3>
      <p>Eliminates noisy accessories without dropping genuine items:</p>
      <ul>
        <li><strong>Head-Noun Exclusion Filter:</strong> Strips trailing <code>fits ...</code> clauses and preserves items whose modifiers mention other parts (e.g., <em>Hydraulic Hose - Deck Plate Cylinder</em>) while strictly rejecting accessories (<em>Hydraulic Hose Clamp</em>, <em>Tie-Rod Cylinder</em>, <em>Hydraulic Tube</em>).</li>
        <li><strong>Learned Synonyms + Batched Borderline AI:</strong> Verifies ambiguous short-named items in compact 40-item AI batches.</li>
        <li><strong>Self-Calibrating Semantic Mode:</strong> Automatically adapts when umbrella prompts (e.g., <em>"ATV parts"</em>) have titles that don't repeat query words.</li>
      </ul>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>Embedded Component Images in Excel</h3>
      <p>Captures crisp product/item thumbnails from JSON-LD, OpenGraph metadata, listing cards, and primary page media. During <code>.xlsx</code> export, the backend fetches images in parallel with <strong>Pillow</strong> and embeds clean <code>84×84</code> thumbnails directly inside your spreadsheet rows (automatically switching to clickable image URLs above 400 rows so massive multi-thousand-row workbooks stay fast and lightweight).</p>
    </td>
    <td width="50%" valign="top">
      <h3>Universal Website &amp; Pagination Engine</h3>
      <p>Built to handle real-world sites of every architecture:</p>
      <ul>
        <li><strong>SSR + SPA Hybrid Fetching:</strong> Runs 12-page batches at 8× adaptive concurrency (auto-throttling on <code>429/503</code>), falling back automatically to isolated background/live Chrome tabs for React/AJAX sites.</li>
        <li><strong>Every Pagination Style:</strong> Query params (<code>?p=</code>, <code>?page=</code>, <code>?page_no=</code>), WordPress paths (<code>/page/2/</code>, <code>/page-2</code>), JS/AJAX click buttons, 40× infinite scroll (auto-stops after 2 empty scrolls), backup numbered anchors, and auto-reset from Page N back to Page 1.</li>
        <li><strong>Subcategories, Redirects &amp; Data Tables:</strong> Auto-upgrades nested subcategory URLs, preserves metadata across HTTP 301/302 redirects and <code>www.</code>/<code>/index</code> variants, and extracts multi-row HTML data tables directly without separate detail pages.</li>
      </ul>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>Terracotta Silk Side Panel Experience</h3>
      <p>A calm, uncluttered Chrome Side Panel built around a tactile weaving aesthetic: animated 3-strand silk progress threads, honest live elapsed timer &amp; queue counter, real-time step activity indicator, collapsible technical details (speed, blueprint hits, AI calls, failed-page diagnostics), full-column searchable row preview with inline cell editing, and Pause / Resume / Stop / Retry Failed controls.</p>
    </td>
    <td width="50%" valign="top">
      <h3>Zero-Storage Privacy &amp; Honest Data</h3>
      <p>No database, no user accounts, no prompt history, and no cloud file storage. Session state lives strictly in ephemeral server RAM (auto-purged after idle TTL) and is wiped immediately when <strong>Clear data immediately after download</strong> is checked. Unavailable attributes are always left cleanly blank — Dataloom never hallucinates or fabricates missing specs.</p>
    </td>
  </tr>
</table>

---

## How Dataloom Works (Visual Workflows)

### 1. Hybrid "Learn Once, Extract 1,000s" Sequence Architecture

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
    API->>AI: Call 1 — Generate ResearchPlan & Dynamic Excel Schema
    AI-->>API: Strategy, Keywords & Editable Columns
    API-->>SP: Preview Plan & Editable Columns
    User->>SP: Customize columns & click Approve & Start Weaving

    Note over CS,AI: Learning & Calibration Phase (~2–3 AI Calls Once per Site)
    CS->>API: Submit Listing Page 1 + Sample Detail Page #1
    API->>AI: Evaluate Page 1 & Synthesize SiteExtractionBlueprint
    AI-->>API: Reusable extraction rules, synonyms & exclusions
    API->>API: Self-test & refine rules against Sample #1 (auto-heal if sparse)

    Note over CS,API: Parallel Turbo Phase (0 AI Calls per Row — Scales to 1,000s)
    loop Until all pages, subcategories, tables & borderline batches finish
        API-->>CS: batch_navigate (up to 12 URLs + listing_urls tag)
        CS->>CS: Fast-fetch 8x concurrently (auto-fallback to bg/live tab for SPAs)
        CS->>API: POST /api/v1/research/step-batch (with requested_url for redirects)
        API->>API: Blueprint extract (< 1 ms/page), merge previews & dedupe
        API-->>SP: Live record count, latest item, activity status & stats
    end

    User->>SP: Preview, filter/edit rows & click Download Excel (.xlsx)
    SP->>API: GET /api/v1/research/{id}/export?format=xlsx&include_images=true&auto_forget=true
    API->>API: Parallel Pillow thumbnails + Streaming OpenPyXL workbook -> Wipe RAM
    API-->>SP: .xlsx binary stream (X-Dataloom-Storage: none)
    SP->>User: Local file download -> Side Panel cleared cleanly
```

---

### 2. Multi-Page Quality, Accuracy & Deduplication Pipeline

```mermaid
flowchart TD
    START["Active Webpage (Search / Category / Homepage / Table)"] --> P1{"On Page 2+?"}
    P1 -- "Yes (?p=N or /page/N/)" --> RESET["Auto-Reset to Page 1"]
    P1 -- "No" --> SCAN["Capture Sanitized DOM, JSON-LD, Links & Tables"]
    RESET --> SCAN

    SCAN --> TYPE{"Page Type"}
    TYPE -- "Multi-Row HTML Data Table" --> TBL["Extract All Rows Directly (Shared-URL Safe)"]
    TYPE -- "Listing / Subcategory / Infinite Scroll" --> FLT{"3-Layer Semantic Filter"}

    FLT -- "Sidebar / Toolbar / Excluded Accessory" --> SKP["Skipped (Logged)"]
    FLT -- "Ambiguous / Short-Named Item" --> BRD["Batched Borderline AI Verifier (40/call)"]
    FLT -- "Clear Match / Learned Synonym" --> QUE["Queue Detail URL + Listing Preview & Thumbnail"]
    BRD -- "Approved" --> QUE

    SCAN --> PAG["Discover Next Page, Backup Anchors, AJAX Clicks or Infinite Scroll"]
    PAG --> QUE

    QUE --> FET["Parallel Fast-Fetch (8x) + Redirect Tracking + SPA Tab Fallback"]
    FET --> SUB{"Actually a Nested Subcategory?"}
    SUB -- "Yes" --> SCAN
    SUB -- "No (Detail Page)" --> EXT["Blueprint Local Extract + Multi-Sample Self-Heal"]

    EXT --> MRG["Merge Listing Preview + Detail Specs + Primary Image"]
    MRG --> DED["Deduplicate (SKU / Entity Key / dedupe_url_key)"]
    TBL --> DED

    DED --> VAL{"Field Validation"}
    VAL -- "Present on Page" --> NRM["Clean Units, Currency, Numbers & Clickable URLs"]
    VAL -- "Unavailable" --> BLK["Leave Cell Blank (Never Fabricated)"]

    NRM --> EXP["OpenPyXL Excel (+ Embedded Thumbnails) / CSV / JSON"]
    BLK --> EXP
    EXP --> WPE["Direct Local Download -> Instant Auto-Forget Wipe"]
```

---

## Why Dataloom Stands Out

| Feature | Manual Copy-Paste | Naive AI Scrapers (1 LLM Call/Page) | **Dataloom (Hybrid Blueprint)** |
| :--- | :--- | :--- | :--- |
| **1,000-Item Catalog** | Hours of manual work | 1,000+ AI calls (slow, costly, hits quota) | **~4 AI calls total** + 12-page parallel batches |
| **Bot-Protected & JS Sites** | Works manually | Cloud scraper IPs often blocked (`403`) | Runs inside **your real Chrome session** with SPA fallback |
| **Accuracy on Noisy Searches** | Slow visual sorting | Mixes in accessories/related items | **3-layer head-noun & semantic filtering** |
| **Spreadsheet Schema** | Built by hand | Fixed templates | **100% dynamic & editable** for any prompt |
| **Product Images in Excel** | Save & insert one by one | Usually text URLs only | **Embedded `84×84` thumbnails** right inside `.xlsx` |
| **Missing Data Integrity** | Manual checks | Often hallucinates guesses | **Strictly blank** when not on the page |
| **Privacy & Storage** | Local file | Cloud databases & accounts | **Zero DB · Zero Login · Auto-Forget** |
| **Install & Cost** | Free | Paid subscriptions / API bills | **`106 KB` Chrome Zip · `$0`** |

---

## Works on Any Website (Zero Hardcoding)

Open any website and describe what you want in plain English — Dataloom designs a fresh research plan and Excel sheet every time:

| Use Case | Example Prompt | Auto-Generated Columns |
| :--- | :--- | :--- |
| **Industrial & Auto Parts** | *"Find all hydraulic hoses on this website and collect product names, item numbers, OEM replacement numbers, hose size, thread size, length, PSI rating, prices, images, and product URLs."* | Product Name, Item Number, OEM Numbers, Hose Size, Thread Size, Length, PSI Rating, Price, Image, Product URL |
| **Recipes & Food Blogs** | *"Find all recipes containing paneer on this website. Collect recipe names, ingredients, quantities, cooking time, servings, and instructions."* | Recipe Name, Ingredients, Quantities, Cooking Time, Servings, Instructions, Source URL |
| **Events & Conferences** | *"Find all upcoming events on this website and collect their titles, dates, venues, speakers, and registration links."* | Event Title, Date, Venue, Speakers, Registration Link, Source URL |
| **Software & SaaS Pricing** | *"Compare all software tools listed on this site with their names, categories, key features, and pricing tiers."* | Tool Name, Category, Key Features, Pricing, Source URL |
| **Research & Publications** | *"Collect all papers related to transformers on this site with titles, authors, publication dates, abstracts, and links."* | Title, Authors, Date, Abstract, Source URL |
| **Real Estate & Directories** | *"Find all available commercial properties and collect titles, locations, square footage, prices, photos, and listing URLs."* | Property Title, Location, Area, Price, Image, Listing URL |

---

## Built-In Safety & Responsible Browsing

> [!IMPORTANT]
> Dataloom is engineered strictly for transparent, ethical, user-controlled research:
> - **Zero Storage by Design:** No accounts, no database, no persisted prompts or extracted datasets.
> - **Per-Origin Access Only:** Requests Chrome permission solely for the active site you choose — never inspects unrelated tabs or browsing history.
> - **Respects All Access Gates:** Immediately pauses and notifies you if a page displays a CAPTCHA, login wall, paywall, or rate limit — never bypasses protections.
> - **Read-Only Guardrail:** Blocks potentially mutating UI actions (*Buy Now, Checkout, Place Order, Add to Cart, Delete Account*).
> - **Full Human Control:** Edit columns before scanning, Pause/Resume/Stop/Retry Failed mid-run, and filter, edit, or remove individual rows before downloading.

---

## Repository Structure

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
├── demo-sites/                            # Two local multi-page HTML test catalogs (Hoses & Recipes)
├── docs/gemini-setup.md                   # Google AI Studio Free Tier key setup guide
└── render.yaml                            # 1-click $0 Render Free Tier deployment blueprint
```

---

## Deploy Your Own Instance for $0

<details>
<summary><strong>Deploy Stateless Backend on Render ($0) + Build Custom Release Zip</strong></summary>

### 1. Deploy Backend on Render ($0 Free Tier)
1. Get a free Gemini API key (no credit card required) at [aistudio.google.com/apikey](https://aistudio.google.com/apikey) — see [docs/gemini-setup.md](docs/gemini-setup.md).
2. Open [Render Blueprints](https://dashboard.render.com/blueprints) → **New Blueprint Instance** → connect your fork of this repo (`render.yaml` automatically configures Python `3.13.5` on the Free tier).
3. Set `GEMINI_API_KEY` and click **Deploy Blueprint**. Copy your service URL (e.g., `https://dataloom-backend.onrender.com`).

### 2. Build & Package Your Own Shareable `dataloom-extension.zip`
Bake your Render backend URL directly into the extension so anyone can install and use it with zero configuration:

```powershell
cd extension
npm install
$env:VITE_API_BASE_URL="https://your-service-name.onrender.com"
npm run package
```

Upload `extension/dataloom-extension.zip` to a **GitHub Release** — your direct download URL is automatically `https://github.com/<user>/<repo>/releases/latest/download/dataloom-extension.zip`.

</details>

---

## Local Development & Automated Testing

<details>
<summary><strong>Run Backend, Extension & Local Demo Sites Locally</strong></summary>

### 1. Backend API (`http://127.0.0.1:8000`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Run all 37 automated tests
pytest -v

# Start server (runs in offline Dev Mock Mode by default; add GEMINI_API_KEY in .env for live Gemini)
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
