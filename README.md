<div align="center">

# Dataloom

### Autonomous AI Website Research & Excel Extraction — Right in Your Chrome Side Panel

> **You ask. Dataloom researches. Excel is ready — then everything is forgotten.**

<p>
  <a href="https://github.com/KhannakPGupta/Dataloom/releases">
    <img src="https://img.shields.io/badge/⬇%20Download%20Chrome%20Extension-94%20KB%20Zip-264E36?style=for-the-badge" alt="Download Chrome Extension" />
  </a>
</p>

<p>
  <img src="https://img.shields.io/badge/Chrome%20Extension-Manifest%20V3-1F2421?style=flat-square&logo=googlechrome&logoColor=white" alt="Chrome Manifest V3" />
  <img src="https://img.shields.io/badge/AI-Gemini%203.5%20Flash%20Lite-264E36?style=flat-square&logo=googlegemini&logoColor=white" alt="Gemini 3.5 Flash Lite" />
  <img src="https://img.shields.io/badge/Engine-FastAPI%20%2B%20OpenPyXL-B56E2B?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI + OpenPyXL" />
  <img src="https://img.shields.io/badge/Privacy-Zero%20Storage%20%C2%B7%20Auto--Forget-4A4E47?style=flat-square" alt="Zero Storage" />
</p>

[Install Chrome Extension](#-use-dataloom-in-chrome-3-steps--30-seconds) ·
[Workflow Diagrams](#-how-dataloom-works-visual-workflows) ·
[Why Dataloom](#-why-dataloom-stands-out) ·
[Example Prompts](#-works-on-any-website-zero-hardcoding) ·
[Self-Host Free ($0)](#-deploy-your-own-instance-for-0)

</div>

---

> [!NOTE]
> **Why I Built This:** Inspired by watching my father spend hours manually browsing supplier catalogs and copying product specs into Excel for his business, Dataloom automates repetitive web data entry down to a single plain-English prompt. Because it has zero hardcoded industry rules, the exact same tool works for business sourcing, recipes, events, research papers, real estate, software comparisons, and more.

---

## Use Dataloom in Chrome (3 Steps · 30 Seconds)

Works on **Chrome, Edge, Brave, Arc, and Opera** (Windows, macOS, Linux). **No Python, no Node.js, no login, and no setup required.**

| Step | Action | What You Do |
| :---: | :--- | :--- |
| **1** | **Download (~94 KB)** | Open the [**GitHub Releases**](https://github.com/KhannakPGupta/Dataloom/releases) page, download **`dataloom-extension.zip`**, and unzip it into a folder on your computer. |
| **2** | **Add to Chrome** | Go to **`chrome://extensions`** → turn on **Developer mode** *(top-right switch)* → click **Load unpacked** → select the unzipped folder. |
| **3** | **Research & Export** | Pin the **Dataloom** icon, visit **any website**, click Dataloom to open the **Side Panel**, type what you want to collect, and click **Download Excel (`.xlsx`)**. |

> [!TIP]
> **Works Out of the Box:** Dataloom connects automatically to the shared free-tier AI engine — no API key needed. If shared quota is ever busy, click the small **Settings gear** inside the Side Panel to optionally paste your own free Gemini key from [aistudio.google.com/apikey](https://aistudio.google.com/apikey).

### Inside the Side Panel — From Prompt to Excel

```mermaid
flowchart LR
    S1["1. Visit Any Website"] --> S2["2. Open Dataloom Side Panel"]
    S2 --> S3["3. Enter Natural-Language Prompt"]
    S3 --> S4["4. Review AI Plan & Edit Columns"]
    S4 --> S5["5. Watch Live 6x Parallel Extraction"]
    S5 --> S6["6. Download Formatted Excel (.xlsx)"]
    S6 --> S7["7. Auto-Forget Wipes All Data"]
```

---

## How Dataloom Works (Visual Workflows)

### 1. Hybrid "Learn Once, Extract 1,000s" System Architecture

Instead of calling Gemini on every single webpage (which is slow and burns free quota), Dataloom uses Gemini to **learn the site's layout once** (~3–4 calls total), then switches to **6× parallel local fetching + deterministic blueprint extraction** at zero AI cost per row:

```mermaid
sequenceDiagram
    actor User
    participant SP as Chrome Side Panel
    participant CS as Browser Content Script
    participant API as Stateless FastAPI Engine
    participant AI as Google Gemini 3.5 Flash Lite

    User->>SP: Enter prompt on any website
    SP->>CS: Capture sanitized active page snapshot
    CS-->>SP: Title, search bars, links, JSON-LD, tables
    SP->>API: POST /research/plan
    API->>AI: Call 1 - Create ResearchPlan & Excel Schema
    AI-->>API: Plan + Dynamic Columns
    API-->>SP: Preview Plan & Editable Columns
    User->>SP: Click Approve & Start

    Note over CS,AI: Learning Phase (~2-3 AI Calls Once per Website)
    CS->>API: Send first listing page + first sample item page
    API->>AI: Evaluate sample & synthesize SiteExtractionBlueprint
    AI-->>API: Reusable rules (JSON-LD keys, table labels, title & URL patterns)

    Note over CS,API: Turbo Phase (0 AI Calls per Row - Handles 1,000s of Rows)
    loop Until all matching pages are collected
        API-->>CS: batch_navigate (6 URLs at once)
        CS->>CS: Fetch 6 same-origin pages in parallel (SPA tab fallback if needed)
        CS->>API: POST /research/step-batch (6 snapshots in 1 request)
        API->>API: Apply Blueprint locally (< 1 ms/page) + Merge & Deduplicate
        API-->>SP: Live stats (Records, Blueprint Hits, AI Calls, Speed pg/s)
    end

    User->>SP: Click Download Excel (.xlsx)
    SP->>API: GET /research/export?format=xlsx&auto_forget=true
    API-->>SP: Streamed OpenPyXL .xlsx bytes + RAM wiped immediately
    SP->>User: Local Blob Download -> UI state wiped clean
```

---

### 2. Multi-Page Data Merging, Quality & Zero-Storage Pipeline

Websites rarely show everything on one page. Dataloom merges listing cards with full detail pages, skips unrelated clutter, never guesses missing values, and leaves zero trace after export:

```mermaid
flowchart TD
    L["Listing / Search Page"] --> F{"Relevance Filter"}
    F -- "Sidebar ads / unrelated items" --> SK["Skipped (Logged in Progress)"]
    F -- "Matches User Objective" --> LP["Capture Listing Previews (Title, Price)"]
    F -- "Next Page / Load More" --> PG["Queue Pagination Automatically"]

    LP --> DP["Open Detail Page (6x Parallel Fast Fetch)"]
    DP --> EX["Extract JSON-LD, Spec Tables, Lists & Text"]
    EX --> MG["Merge Listing Preview + Detail Specs"]
    MG --> DD["Deduplicate by Product Code / Entity Key / Canonical URL"]
    DD --> VL{"Field Validation"}
    VL -- "Value Found" --> OK["Normalize Units, Currency, Numbers & Clickable URLs"]
    VL -- "Not on Page" --> BL["Leave Cell Blank (Never Fabricated)"]

    OK --> XL["Streaming OpenPyXL Excel Builder (1,000-10,000+ Rows)"]
    BL --> XL
    XL --> DL["Direct Local Computer Download (.xlsx / .csv / .json)"]
    DL --> WF["Instant Auto-Forget (Server RAM & Extension Cleared)"]
```

---

## Why Dataloom Stands Out

| Feature | Manual Copy-Paste | Naive AI Scrapers (1 LLM Call/Page) | **Dataloom (Hybrid Blueprint)** |
| :--- | :--- | :--- | :--- |
| **1,000-Product Catalog** | Hours of tedious clicking | 1,000+ AI calls (hits rate limits & stalls) | **~4 AI calls total** + 6× parallel batches |
| **Bot-Protected Real Sites** | Works manually | Cloud server IPs often blocked (`403`) | Runs inside **your real Chrome session** |
| **Column Setup** | Manual spreadsheet setup | Often hardcoded to one template | **100% dynamic & editable** for any prompt |
| **Missing Data Handling** | Manual checking | Frequently hallucinates values | **Strictly blank** when unavailable |
| **Data Privacy & Storage** | Local file | Stored in cloud dashboards/databases | **Zero DB · Instant Auto-Forget** after download |
| **Install & Cost** | Free | Subscriptions / API billing | **~94 KB Chrome Zip · \$0** |

---

## Works on Any Website (Zero Hardcoding)

Open any website and describe what you want in natural language — Dataloom builds a fresh plan and spreadsheet schema every time:

| Use Case | Example Prompt | Auto-Generated Columns |
| :--- | :--- | :--- |
| **Business & Industrial Parts** | *"Find all agricultural hoses on this website and collect product names, product codes, diameters, materials, pressure ratings, lengths, and prices."* | Product Name, Product Code, Diameter, Material, Pressure Rating, Length, Price, Source URL |
| **Recipes & Meal Prep** | *"Find all recipes containing paneer on this website. Collect recipe names, ingredients, quantities, cooking time, servings, and instructions."* | Recipe Name, Ingredients, Quantities, Cooking Time, Servings, Instructions, Source URL |
| **Events & Conferences** | *"Find all upcoming events on this website and collect their titles, dates, venues, and registration links."* | Event Title, Date, Venue, Registration Link, Source URL |
| **Software & Pricing** | *"Find all software tools mentioned on this site and compare their names, categories, key features, and pricing."* | Tool Name, Category, Key Features, Pricing, Source URL |
| **Research & Literature** | *"Collect all research papers related to transformers on this website with titles, authors, dates, and abstracts."* | Title, Authors, Date, Abstract, Source URL |
| **Real Estate & Listings** | *"Find all available commercial properties and collect titles, locations, square footage, prices, and listing links."* | Property Title, Location, Area, Price, Source URL |

---

## Built-In Safety & Responsible Browsing

> [!IMPORTANT]
> Dataloom is designed strictly for ethical, user-controlled research:
> - **Zero Storage by Design:** No accounts, no database, no saved prompts or datasets.
> - **Per-Origin Permission Only:** Asks Chrome permission only for the exact site you are researching — never accesses unrelated tabs or browsing history.
> - **Never Bypasses Gates:** Automatically pauses and informs you if a page presents a CAPTCHA, login wall, paywall, or rate limit.
> - **Read-Only Guardrail:** Blocks potentially mutating actions (*Checkout, Buy Now, Place Order, Delete Account*).
> - **Full Live Controls:** Pause, Resume, Stop, Retry Failed Pages, and edit or delete any row before exporting.

---

## Repository Structure

```text
Dataloom/
├── backend/                          # Stateless Python FastAPI engine (zero database)
│   ├── app/
│   │   ├── main.py                   # FastAPI app, CORS, /health, & per-IP rate limiter
│   │   ├── config.py                 # Typed environment settings (Gemini / Mock Mode)
│   │   ├── rate_limit.py             # In-memory sliding-window rate limiter
│   │   ├── models/research.py        # Domain-agnostic schemas, blueprints & batch DTOs
│   │   ├── engine/
│   │   │   ├── llm_client.py         # Gemini 3.5 Flash Lite structured outputs + Mock Mode
│   │   │   ├── blueprint.py          # Deterministic local blueprint extractor (0 AI calls/row)
│   │   │   ├── normalizer.py         # URL canonicalization, merging, deduplication & validation
│   │   │   └── orchestrator.py       # Multi-page planner, batch runner & ephemeral RAM store
│   │   ├── export/exporters.py       # Streaming OpenPyXL .xlsx (10,000+ rows), CSV & JSON
│   │   └── routers/research_router.py
│   ├── tests/                        # 17 automated tests (200-part <=4 AI calls, 2,000-row .xlsx)
│   ├── .python-version               # Pinned Python 3.13.5 for Render prebuilt wheels
│   └── requirements.txt
├── extension/                        # Chrome Manifest V3 Side Panel Extension (~94 KB zip)
│   ├── public/manifest.json          # MV3 manifest (sidePanel, downloads, per-origin access)
│   ├── scripts/
│   │   ├── build-scripts.mjs         # esbuild bundler for background.js & content.js
│   │   └── package-zip.mjs           # 1-command release packager (`npm run package`)
│   └── src/
│       ├── background/service_worker.ts  # 6x parallel batch loop + SPA active-tab fallback
│       ├── content/content_script.ts     # DOM / JSON-LD / table distiller & batch fetcher
│       ├── shared/                       # Typed API client & Chrome message contracts
│       └── sidepanel/                    # Warm editorial React + TypeScript + Tailwind UI
├── demo-sites/                       # Two local multi-page HTML test sites (Hoses & Recipes)
├── docs/gemini-setup.md              # Google AI Studio Free Tier key setup guide
└── render.yaml                       # 1-click $0 Render Free Tier deployment blueprint
```

---

## Deploy Your Own Instance for $0

<details>
<summary><strong>Deploy Stateless Backend on Render ($0) + Build Custom Release Zip</strong></summary>

### 1. Deploy Backend on Render ($0 Free Tier)
1. Create a free Gemini API key (no credit card required) at [aistudio.google.com/apikey](https://aistudio.google.com/apikey) — see [docs/gemini-setup.md](docs/gemini-setup.md).
2. Go to [Render Blueprints](https://dashboard.render.com/blueprints) → **New Blueprint Instance** → connect your fork of this repo (`render.yaml` configures Python `3.13.5` on the Free plan automatically).
3. Paste your `GEMINI_API_KEY` and click **Deploy Blueprint**. Copy your live URL (e.g., `https://dataloom-backend.onrender.com`).

### 2. Package a Shareable ~94 KB `dataloom-extension.zip`
Bake your Render URL into the extension so anyone can install and use it with zero setup:

```powershell
cd extension
npm install
$env:VITE_API_BASE_URL="https://your-service-name.onrender.com"
npm run package
```

Upload `extension/dataloom-extension.zip` to a **GitHub Release** and share the link!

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

# Run all 17 automated tests (200-part <=4 LLM calls, 2,000-row streaming .xlsx, Real-HTML MVP)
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
