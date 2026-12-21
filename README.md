# Dataloom

**AI-Powered Autonomous Website Research and Data Collection Agent**

> **The user asks. Dataloom researches. Excel is ready.**

Dataloom is a general-purpose AI research agent that accepts a natural-language objective on any website, plans how to find the requested information, navigates across search results, listings, pagination, and detail pages, extracts and cleans structured records, and downloads a formatted Excel (`.xlsx`) workbook directly to the user's computer.

## Core Components

- **Chrome Extension (Side Panel, Manifest V3):** Natural-language task input, live research plan & editable column schema preview, active-tab autonomous browsing with pause/resume/stop controls, and direct local `.xlsx` / `.csv` / `.json` downloads.
- **Backend Research Engine (Python + FastAPI):** Modular, domain-agnostic AI pipeline (task interpretation, dynamic schema generation, planning, relevance filtering, structured extraction, deduplication, validation, and styled Excel workbook generation) powered by the **Google Gemini API Free Tier** (with an explicit offline **Mock Mode** for development).
- **Companion Website (React + TypeScript + Tailwind CSS):** Manage saved templates, view lightweight research history, inspect/edit active datasets, and manage account & privacy settings.
- **Database & Auth (Built-in JWT + SQLAlchemy):** Runs on local **SQLite** with zero setup while developing, and switches to **Neon Postgres Free Tier** (auto-wakes, no 7-day manual unpausing) via `DATABASE_URL` when deployed. Stores only accounts, templates, and lightweight history summaries — extracted rows stay ephemeral and download locally.

## Repository Structure

```text
Dataloom/
├── backend/     # Python FastAPI research engine, built-in auth, & Excel export service
├── extension/   # Chrome Manifest V3 Side Panel extension (React + TypeScript)
├── website/     # Companion web dashboard (React + TypeScript + Tailwind CSS)
└── docs/        # Database, deployment, and architecture guides
```

## Status

Currently in active step-by-step development:
- [x] Step 1: Repository initialization, safety files, and monorepo layout
- [x] Step 2: Backend foundation & health check
- [x] Step 3: Built-in JWT auth & SQLAlchemy database (SQLite locally → Neon Postgres on deploy — see [docs/database-and-deploy.md](docs/database-and-deploy.md))
- [x] Step 4: Autonomous research agent engine (Gemini structured outputs + domain-agnostic Mock Mode, planning, multi-page navigation, relevance filtering, merging, deduplication, & guardrails)
- [x] Step 5: Excel (`.xlsx`), CSV, and JSON export engine + user-saved Excel workbooks ("Continue Later" across sessions & websites)
- [x] Step 6: Chrome Side Panel extension & active-tab automation (`extension/`)
- [x] Step 7: Companion website dashboard (`website/`, deploy-ready for Vercel Free Tier)
- [ ] Step 8: End-to-end MVP testing (product research & recipe research)

## Running the Backend Locally

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Run automated tests
pytest

# Start the API server (http://127.0.0.1:8000/health and /docs)
uvicorn app.main:app --reload
```

## Loading the Chrome Extension Locally

```powershell
cd extension
npm install
npm run build
```

1. Open Chrome and navigate to `chrome://extensions`.
2. Turn on **Developer mode** (top right).
3. Click **Load unpacked** and select `Dataloom/extension/dist`.
4. Pin **Dataloom** and click its toolbar icon on any website to open the Side Panel.

## Running the Companion Website Locally

```powershell
cd website
npm install
npm run dev
```

Open `http://localhost:5173` to sign in, preview saved Excel workbooks, inspect research history, manage reusable templates, and adjust privacy settings.
