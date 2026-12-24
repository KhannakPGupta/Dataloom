# Dataloom

**AI-Powered Autonomous Website Research & Excel Extraction Agent**

> **The user asks. Dataloom researches. Excel is ready — then everything is forgotten.**

Dataloom is a general-purpose, **zero-storage** Chrome Side Panel extension powered by a tiny stateless AI engine. Open any website (from industrial catalogs like `partsasap.com` to recipe sites, event listings, or directories), describe in plain English what you want to collect, and Dataloom autonomously searches, filters out unrelated noise, visits listing and detail pages across pagination, extracts **hundreds or thousands of clean rows** into a formatted Excel (`.xlsx`) workbook, downloads it straight to your computer, and **immediately wipes all data and prompts from memory**.

- **Zero Login & Zero Database:** No accounts, no tracking, no stored datasets.
- **Built for 1,000s of Rows (Hybrid Blueprint Engine):** Gemini analyzes the website once (on the first sample page, using only **~3–4 Gemini calls total**), synthesizes a reusable site-specific extraction blueprint, and extracts the rest of the catalog in **6× parallel batches** locally at high speed.
- **General-Purpose (Zero Hardcoding):** Infers dynamic spreadsheet columns and navigation plans from any natural-language prompt — never fabricates missing fields.
- **Tiny Extension (~94 KB zipped):** Users never install Python, Node, or any libraries.

---

## Install & Use Dataloom in 3 Steps (No Coding Required)

Anyone on a laptop/desktop (**Chrome, Edge, Brave, Arc, or Opera**) can use Dataloom in under 30 seconds:

1. **Download & Unzip:** Go to this repository's **Releases** tab, download `dataloom-extension.zip` (~94 KB), and unzip it into any folder.
2. **Load in Chrome:** Open `chrome://extensions`, turn on **Developer mode** (top right), click **Load unpacked**, and select the unzipped folder.
3. **Research Any Website:** Pin **Dataloom**, open any website, click the Dataloom icon to open the Side Panel right next to the site, type what you want to collect, and click **Download Excel (`.xlsx`)**.

> **Optional:** Click the small **Settings gear** in the Side Panel if you ever want to paste your own free Google AI Studio Gemini key (only needed if the shared free quota is busy).

---

## How the Hybrid Blueprint Engine Works

1. **Plan & Schema (AI Call #1):** Analyzes your active webpage and prompt to propose a research strategy (`site_search`, `direct_listing`, or `category_navigation`) and editable Excel columns.
2. **Sample Listing & Detail Learning (AI Calls #2–#4):** Evaluates the first listing page and first relevant item page, then synthesizes a reusable `SiteExtractionBlueprint` (JSON-LD keys, table/label mappings, title rules, multiline sections, and URL patterns).
3. **Parallel High-Speed Extraction (0 AI Calls per Row):** Fetches up to **6 same-origin pages simultaneously** inside your real Chrome session (with automatic active-tab fallback for client-rendered JS SPAs), merging listing previews with detail specs and deduplicating records.
4. **Streaming Excel & Auto-Forget:** Streams formatted `.xlsx` files via `openpyxl` (`write_only` streaming mode for 500–10,000+ rows with frozen headers, auto-filters, clickable URLs, and blank missing values), downloads via binary `Blob` URL, and wipes all session data from both extension and server RAM.

---

## Repository Structure

```text
Dataloom/
├── backend/       # Stateless Python FastAPI research engine, Hybrid Blueprint, & streaming Excel exporter
├── extension/     # Chrome Manifest V3 Side Panel extension (React + TypeScript + Tailwind CSS)
├── demo-sites/    # Two local multi-page HTML websites (Industrial Hoses & Paneer Recipes) for testing
├── docs/          # Google Gemini Free Tier setup guide
└── render.yaml    # 1-click $0 Render Free Tier deployment blueprint for the stateless backend
```

---

## Deploy Your Own Backend for $0 (Render + GitHub Releases)

### 1. Deploy the Stateless Backend on Render ($0 Free Tier)
1. Get a free Gemini API key (no credit card required) from [aistudio.google.com/apikey](https://aistudio.google.com/apikey) — see [docs/gemini-setup.md](docs/gemini-setup.md).
2. In [Render Dashboard](https://dashboard.render.com/blueprints), click **New Blueprint Instance** and connect your GitHub fork of this repo (`render.yaml` is detected automatically).
3. Paste your `GEMINI_API_KEY` when prompted and deploy. You will get a live HTTPS URL like `https://dataloom-backend.onrender.com`.

### 2. Package a Shareable ~94 KB `dataloom-extension.zip`
Build and zip the extension with your live Render URL baked in so your users never have to configure anything:

```powershell
cd extension
npm install
$env:VITE_API_BASE_URL="https://your-service-name.onrender.com"
npm run package
```

Upload `extension/dataloom-extension.zip` to a **GitHub Release** — and share the link!

---

## Local Development Quick Start

### 1. Run the Stateless Backend (`http://127.0.0.1:8000`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Run all 17 automated tests (Blueprint 200-part <=4 LLM calls, 2,000-row Excel, Real-HTML MVP, Rate Limit)
pytest -v

# Start the FastAPI server (defaults to offline Dev Mock Mode; add GEMINI_API_KEY in .env for live Gemini)
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Build & Load the Chrome Extension Locally

```powershell
cd extension
npm install
npm run build
```

Load `Dataloom/extension/dist` via `chrome://extensions` → **Developer mode** → **Load unpacked**.

### 3. Test Locally on Both Built-In Demo Websites

```powershell
cd demo-sites
python -m http.server 8080 --bind 127.0.0.1
```

Open `http://127.0.0.1:8080` in Chrome to test both **AgriFlow Industrial Supply** (agricultural hoses) and **SpiceBench Recipes** (paneer recipes) through the exact same general-purpose engine.
