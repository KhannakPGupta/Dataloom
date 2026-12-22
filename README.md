# Dataloom

**AI-Powered Autonomous Website Research and Data Collection Agent**

> **The user asks. Dataloom researches. Excel is ready.**

Dataloom is a general-purpose AI research agent that accepts a natural-language objective on any website, plans how to find the requested information, navigates across search results, listings, pagination, and detail pages, filters out unrelated noise, merges & deduplicates records, and downloads a formatted Excel (`.xlsx`) workbook directly to the user's computer — with optional saved workbooks you can continue across other websites later.

## Core Components

- **Chrome Extension (Side Panel, Manifest V3 — `extension/`):** Natural-language task input, optional **"Continue in Saved Workbook"** picker, editable Research Plan & Column Schema preview, active-tab autonomous browsing with Pause / Resume / Stop / Retry controls, and direct local `.xlsx` / `.csv` / `.json` downloads via Chrome's Downloads API.
- **Backend Research Engine (Python + FastAPI — `backend/`):** Modular, domain-agnostic AI pipeline (task interpretation, dynamic schema generation, planning, relevance filtering, structured extraction, listing+detail merging, deduplication, validation, and styled `openpyxl` Excel generation) powered by the **Google Gemini API Free Tier** (with an explicit offline **Dev Mock Mode**).
- **Companion Website (React + TypeScript + Tailwind CSS — `website/`):** Warm editorial workspace with Overview, My Workbooks (live spreadsheet preview + rename/re-download/delete), Research History, optional Templates, and Settings & Privacy (deploy-ready for Vercel Free Tier).
- **Database & Auth (Built-in JWT + SQLAlchemy):** Runs on local **SQLite** with zero setup while developing, and switches to **Neon Postgres Free Tier** (auto-wakes automatically, no 7-day manual pausing) via `DATABASE_URL` when deployed.
- **Local MVP Demo Websites (`demo-sites/`):** Two complete multi-page HTML test sites (**AgriFlow Industrial Supply** and **SpiceBench Recipes**) for safe, repeatable end-to-end testing in Chrome.

## Repository Structure

```text
Dataloom/
├── backend/     # Python FastAPI research engine, built-in auth, & Excel export service
├── extension/   # Chrome Manifest V3 Side Panel extension (React + TypeScript)
├── website/     # Companion web dashboard (React + TypeScript + Tailwind CSS)
├── demo-sites/  # Local multi-page HTML websites for MVP acceptance testing
└── docs/        # Setup & free deployment guides (Gemini Free Tier, SQLite -> Neon)
```

## Build Milestones

- [x] Step 1: Repository initialization, safety files, and monorepo layout
- [x] Step 2: Backend foundation & health check
- [x] Step 3: Built-in JWT auth & SQLAlchemy database (SQLite locally → Neon Postgres on deploy)
- [x] Step 4: Autonomous research agent engine (Gemini structured outputs + domain-agnostic Mock Mode)
- [x] Step 5: Excel (`.xlsx`), CSV, and JSON export engine + user-saved Excel workbooks ("Continue Later")
- [x] Step 6: Chrome Side Panel extension & active-tab automation
- [x] Step 7: Companion website dashboard (deploy-ready for Vercel Free Tier)
- [x] Step 8: Unified UI theme, local multi-page demo websites, real-HTML MVP acceptance tests, & Gemini setup guide

---

## Quick Start (100% Free Local Run)

### 1. Start the Backend API (`http://127.0.0.1:8000`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Run the full automated test suite (auth, research engine, Excel exports, real-HTML MVP tests)
pytest -v

# Start the FastAPI server
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Start the Companion Website (`http://127.0.0.1:5173`)

```powershell
cd website
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

### 3. Build & Load the Chrome Side Panel Extension

```powershell
cd extension
npm install
npm run build
```

1. Open Chrome and go to `chrome://extensions`.
2. Turn on **Developer mode** (top right).
3. Click **Load unpacked** and select `Dataloom/extension/dist`.
4. Pin **Dataloom** and click its toolbar icon on any website to open the Side Panel.

### 4. Try Both MVP Acceptance Tests Live on the Local Demo Sites

```powershell
cd demo-sites
python -m http.server 8080 --bind 127.0.0.1
```

Open `http://127.0.0.1:8080` in Chrome, open either **AgriFlow Supplier** or **SpiceBench Recipes**, and launch the Dataloom Side Panel!

---

## Guides

- **Switch from Mock Mode to Live Gemini AI (Free Tier):** [docs/gemini-setup.md](docs/gemini-setup.md)
- **Database & \$0 Cloud Deployment (Vercel + Render/Koyeb + Neon Postgres):** [docs/database-and-deploy.md](docs/database-and-deploy.md)
