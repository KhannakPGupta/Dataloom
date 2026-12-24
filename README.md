<div align="center">

# Dataloom

### AI-Powered Autonomous Website Research & Excel Extraction Agent

> **You ask. Dataloom researches. Excel is ready — then everything is forgotten.**

<p>
  <img src="https://img.shields.io/badge/Chrome%20Extension-Manifest%20V3-264E36?style=for-the-badge&logo=googlechrome&logoColor=white" alt="Chrome Manifest V3" />
  <img src="https://img.shields.io/badge/AI%20Engine-Gemini%202.5%20Flash-1F2421?style=for-the-badge&logo=googlegemini&logoColor=white" alt="Gemini 2.5 Flash" />
  <img src="https://img.shields.io/badge/Backend-FastAPI%20%2B%20OpenPyXL-B56E2B?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI + OpenPyXL" />
  <img src="https://img.shields.io/badge/Storage-Zero%20DB%20%C2%B7%20Auto--Forget-264E36?style=for-the-badge" alt="Zero Storage" />
  <img src="https://img.shields.io/badge/Download%20Size-~94%20KB-4A4E47?style=for-the-badge" alt="94 KB Zip" />
</p>

[Install in 30 Seconds](#-install--use-in-3-steps-no-coding-required) ·
[The Story Behind Dataloom](#-the-story-behind-dataloom) ·
[How It Works](#-how-it-works-learn-once-extract-1000s) ·
[Example Prompts](#-what-you-can-ask-dataloom) ·
[Self-Host Free ($0)](#-deploy-your-own-instance-for-0)

</div>

---

## The Story Behind Dataloom

Dataloom began at home, watching my father run his business.

Like thousands of small and mid-sized business owners, a huge part of his work involves researching supplier catalogs online — searching for specific components like agricultural hoses, valves, and industrial fittings, clicking through dozens of listing pages, opening individual product pages one by one, and manually copying part numbers, diameters, materials, pressure ratings, lengths, and prices into Excel spreadsheets.

What looks simple on paper quietly eats up **hours of repetitive, error-prone data entry**. Opening 200 product tabs just to build one clean comparison sheet is exhausting, slow, and takes time away from actually running the business.

**Dataloom was built to eliminate that grind.** Instead of manually browsing and copy-pasting row after row, you simply open a website, open Dataloom's Side Panel right next to it, and describe what you need in plain English. Dataloom figures out how to search the site, skips unrelated items, visits every relevant page, cleans and deduplicates the results, and hands you a polished Excel workbook ready for immediate use.

Even though Dataloom was inspired by industrial product sourcing and business data entry, it was **deliberately engineered with zero hardcoded industry rules**. The exact same general-purpose engine adapts on the fly to virtually any research task — whether you are a business owner building supplier price sheets, a student compiling research papers, a home cook gathering recipes, a recruiter or job seeker tracking openings, or an analyst comparing software tools and real estate listings.

---

## Install & Use in 3 Steps (No Coding Required)

Dataloom runs directly inside **Chrome, Edge, Brave, Arc, or Opera** on Windows, macOS, and Linux. Users never need to install Python, Node.js, or create an account.

1. **Download the Extension (~94 KB):**
   Head to the [**Releases**](https://github.com/KhannakPGupta/Dataloom/releases) page, download **`dataloom-extension.zip`**, and unzip it into any folder on your computer.
2. **Load into Your Browser:**
   Open `chrome://extensions` in your address bar, switch on **Developer mode** (top right), click **Load unpacked**, and select the unzipped folder.
3. **Ask & Export to Excel:**
   Pin **Dataloom**, visit any website, click the Dataloom toolbar icon to open the Side Panel, type what you want to collect, approve the auto-generated plan & columns, and click **Download Excel (`.xlsx`)**.

> **Zero Friction, Zero Accounts:** Dataloom works out of the box using a shared free-tier AI backend. If shared quota is ever busy, click the small **Settings gear** in the Side Panel to optionally paste your own free Gemini API key from [aistudio.google.com/apikey](https://aistudio.google.com/apikey).

---

## What You Can Ask Dataloom

Dataloom never asks you to pick a template or configure CSS selectors. It reads your prompt, inspects the website, and dynamically creates the right spreadsheet structure every time:

| Domain | Example Natural-Language Prompt | Columns Dataloom Infers Automatically |
| :--- | :--- | :--- |
| **Industrial & Business Sourcing** | *"Find all agricultural hoses on this website and collect their product names, product codes, diameters, materials, pressure ratings, lengths, and prices."* | Product Name, Product Code, Diameter, Material, Pressure Rating, Length, Price, Source URL |
| **Recipes & Food Research** | *"Find all recipes containing paneer on this website. Collect recipe names, ingredients, quantities, cooking time, servings, and instructions."* | Recipe Name, Ingredients, Quantities, Cooking Time, Servings, Instructions, Source URL |
| **Events & Conferences** | *"Find all upcoming events on this website and collect their titles, dates, venues, and registration links."* | Event Title, Date, Venue, Registration Link, Source URL |
| **SaaS & Product Comparison** | *"Find all software tools listed on this directory and compare their names, categories, key features, and pricing tiers."* | Tool Name, Category, Key Features, Pricing, Source URL |
| **Academic & Reading Lists** | *"Collect all research papers related to computer vision on this site with titles, authors, publication dates, and abstracts."* | Title, Authors, Publication Date, Abstract, Source URL |
| **Real Estate & Directories** | *"Find all listed commercial properties and collect titles, locations, square footage, prices, and listing URLs."* | Property Title, Location, Area, Price, Source URL |

---

## How It Works: "Learn Once, Extract 1,000s"

Traditional AI scrapers call an LLM on every single webpage — meaning 1,000 products would take 1,000+ AI requests, hit free-tier limits instantly, and crawl for over an hour.

Dataloom solves this with a **Hybrid Blueprint Engine** that combines Gemini's reasoning with fast local deterministic extraction and **6× parallel fetching**:

```mermaid
flowchart LR
    A["1. User Prompt + Active Page"] --> B["2. AI Research Plan & Editable Columns"]
    B --> C["3. Sample Listing & First Item Page"]
    C --> D["4. Gemini Synthesizes Site Blueprint (~4 AI Calls Total)"]
    D --> E["5. 6x Parallel Browser Fetch & Local Extraction (0 AI Calls / Row)"]
    E --> F["6. Merge Listing + Detail, Deduplicate & Validate"]
    F --> G["7. Streaming Excel (.xlsx) Download + Instant Auto-Forget"]
```

### Why It Handles Large Catalogs Smoothly

| Capability | How Dataloom Does It |
| :--- | :--- |
| **Ultra-Low AI Usage** | Uses **~3–4 Gemini calls total** per website (Plan + Sample Listing + Sample Detail + Blueprint Synthesis). Remaining hundreds or thousands of pages extract locally in `< 1 ms` per page, with a capped Gemini fallback only for rare outlier layouts. |
| **6× Parallel Speed** | Fetches up to **6 same-origin pages simultaneously** inside the user's real browser session (preserving cookies and real browser rendering), automatically falling back to the active tab for JS-only SPA pages. |
| **Listing + Detail Merging** | Captures partial data from listing cards (like thumbnails/prices) and merges it cleanly with deep technical specifications from detail pages (`JSON-LD`, `<dl>`, multi-column `<table>`, and main text). |
| **Intelligent Relevance Filtering** | Skips unrelated categories, ads, and sidebar recommendations so your spreadsheet stays clean — and never invents or fabricates missing values (unavailable fields stay blank). |
| **High-Scale Streaming Excel** | Switches automatically to `openpyxl` **`write_only` streaming mode** at 500+ rows to build formatted **1,000–10,000+ row** `.xlsx` workbooks (frozen header row, Excel auto-filters, clickable hyperlinks, auto-fitted column widths, wrapped multiline text, plus a `Research Summary` sheet) and downloads via binary `Blob` URL. |
| **Live User Control** | Watch live counters (**Visited, Relevant, Records, Skipped, Failed, Blueprint Local Hits, AI Calls, Speed `pg/s`, Elapsed Time**) with **Pause, Resume, Stop, Retry Failed**, and inline cell editing before export. |

---

## Privacy, Zero Storage & Responsible Browsing

- **Zero Persistent Storage:** No database, no user accounts, no saved history. Research sessions live briefly in ephemeral RAM only while running, auto-expire if idle, and are **wiped immediately** from both server memory and the extension the moment your Excel file downloads (**Auto-Forget** is enabled by default).
- **Least-Privilege Extension Permissions:** Requests host access **only for the specific website** you ask Dataloom to research — never reads unrelated tabs or browsing history.
- **Honest Data Only:** Missing fields are left cleanly blank rather than guessed or hallucinated.
- **Respectful Automation:** Dataloom never bypasses CAPTCHAs, login walls, paywalls, or anti-bot gates. If a site blocks automated access, Dataloom pauses immediately and explains the limitation clearly. Potentially mutating buttons (like *Checkout*, *Buy Now*, or *Delete*) are blocked automatically.
- **Transparent AI Disclosure:** Clearly indicates when sanitized text snippets are sent to Google Gemini vs. offline Dev Mock Mode.

---

## Architecture & Repository Layout

```text
Dataloom/
├── backend/                     # Stateless Python FastAPI engine (zero database)
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, health check, in-memory rate limiter
│   │   ├── config.py            # Typed environment settings (Gemini / Mock Mode)
│   │   ├── rate_limit.py        # Sliding-window per-IP rate limiter protecting shared key
│   │   ├── models/research.py   # Domain-agnostic schemas, blueprints, & batch contracts
│   │   ├── engine/
│   │   │   ├── llm_client.py    # Gemini 2.5 Flash structured outputs + domain-agnostic Mock Mode
│   │   │   ├── blueprint.py     # Deterministic local blueprint evaluator & extractor (0 AI calls/row)
│   │   │   ├── normalizer.py    # URL canonicalization, merging, deduplication & validation
│   │   │   └── orchestrator.py  # Multi-page planner, parallel batch runner & auto-forget RAM store
│   │   ├── export/exporters.py  # High-scale streaming .xlsx (OpenPyXL), CSV & JSON exporters
│   │   └── routers/research_router.py
│   ├── tests/                   # 17 automated tests (200-part <=4 LLM calls, 2,000-row Excel, Real-HTML MVP)
│   ├── .python-version          # Pinned Python 3.13.5 for Render prebuilt wheels
│   └── requirements.txt
├── extension/                   # Chrome Manifest V3 Side Panel Extension (~94 KB zipped)
│   ├── public/manifest.json     # MV3 manifest with sidePanel, downloads & per-origin host permissions
│   ├── scripts/
│   │   ├── build-scripts.mjs    # esbuild bundler for background.js & content.js with build-time API URL
│   │   └── package-zip.mjs      # 1-command cross-platform release packager (`npm run package`)
│   └── src/
│       ├── background/service_worker.ts  # 6x parallel batch loop + SPA active-tab fallback
│       ├── content/content_script.ts     # General-purpose DOM/JSON-LD/table distiller & fast batch fetcher
│       ├── shared/                       # Typed API client & Chrome extension message contracts
│       └── sidepanel/                    # Warm editorial React + TypeScript + Tailwind Side Panel UI
├── demo-sites/                  # Two real multi-page HTML test sites (Agricultural Hoses & Paneer Recipes)
├── docs/gemini-setup.md         # Free Google AI Studio Gemini API setup guide
└── render.yaml                  # 1-click $0 Render Free Tier deployment blueprint
```

---

## Deploy Your Own Instance for $0

Want to host your own private or shareable copy of Dataloom completely free?

<details>
<summary><strong>Step-by-step $0 Render Deployment + Custom Release Zip</strong></summary>

### 1. Deploy the Stateless Backend on Render ($0 Free Tier)
1. Get a free Gemini API key (no credit card required) from [aistudio.google.com/apikey](https://aistudio.google.com/apikey) — see [docs/gemini-setup.md](docs/gemini-setup.md).
2. Open [Render Blueprints](https://dashboard.render.com/blueprints) → **New Blueprint Instance** → connect your fork of this repo (`render.yaml` configures everything automatically on the Free plan with Python `3.13.5`).
3. Paste your `GEMINI_API_KEY` and deploy. Copy your live service URL (e.g., `https://dataloom-backend.onrender.com`).

### 2. Build & Package Your Extension Zip (`~94 KB`)
Bake your live Render URL directly into the extension so anyone who installs it can use it immediately with zero setup:

```powershell
cd extension
npm install
$env:VITE_API_BASE_URL="https://your-service-name.onrender.com"
npm run package
```

Upload the generated `extension/dataloom-extension.zip` to your repository's **GitHub Releases** page and share the link!

</details>

---

## Local Development & Automated Tests

<details>
<summary><strong>Run Backend, Extension & Local Demo Sites on Your Machine</strong></summary>

### 1. Start the Stateless Backend (`http://127.0.0.1:8000`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Run all 17 automated tests (Blueprint 200-part <=4 AI calls, 2,000-row streaming .xlsx, Real-HTML MVP)
pytest -v

# Start server (runs in offline Dev Mock Mode by default; add GEMINI_API_KEY in .env for live Gemini)
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Build the Chrome Extension Locally

```powershell
cd extension
npm install
npm run build
```

Load `Dataloom/extension/dist` via `chrome://extensions` → **Developer mode** → **Load unpacked**.

### 3. Test End-to-End on the Included Multi-Page Demo Sites

```powershell
cd demo-sites
python -m http.server 8080 --bind 127.0.0.1
```

Open `http://127.0.0.1:8080` in Chrome to test both **AgriFlow Industrial Supply** (agricultural hoses) and **SpiceBench Recipes** (paneer recipes) through the exact same general-purpose extraction engine.

</details>
