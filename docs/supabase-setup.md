# Setting Up Supabase for Dataloom (100% Free Tier)

Supabase provides Dataloom's **PostgreSQL database**, **user accounts (login/signup)**, and **Row Level Security** (so every user's research data stays completely private) — all on a free tier that requires **no credit card**.

> **Note:** You can still run Dataloom's backend and automated tests locally without Supabase (using `DEV_AUTH_BYPASS=true` and in-memory storage). Follow these steps whenever you are ready to connect your real cloud database and user login.

---

## Step 1: Create a Free Supabase Project

1. Go to [https://supabase.com](https://supabase.com) and click **Start your project** (you can sign in with your GitHub account).
2. Click **New Project**.
3. Choose:
   - **Name:** `dataloom`
   - **Database Password:** Generate a strong password and save it somewhere safe.
   - **Region:** Pick the region closest to you.
   - **Plan:** **Free** (\$0/month).
4. Click **Create new project** and wait about 1–2 minutes for it to finish setting up.

---

## Step 2: Create Dataloom's Tables & Security Rules

1. In your Supabase project's left sidebar, click **SQL Editor**.
2. Click **New query**.
3. Open `supabase/migrations/001_initial_schema.sql` from this repository and copy its entire contents.
4. Paste it into the Supabase SQL Editor and click **Run** (or press `Ctrl+Enter`).
5. You should see `Success. No rows returned`.
6. To verify, click **Table Editor** in the left sidebar — you will see all 7 tables:
   - `profiles`
   - `research_tasks`
   - `task_pages`
   - `datasets`
   - `dataset_records`
   - `exports`
   - `templates`

---

## Step 3: Copy Your Project Credentials into `.env`

1. In Supabase, go to **Project Settings** (gear icon at the bottom-left) → **API** (or **Data API / API Keys**).
2. Copy these values into a private `.env` file in the root of your `Dataloom` folder (copied from `.env.example`):
   - **Project URL** → `SUPABASE_URL` (and `VITE_SUPABASE_URL`)
   - **Anon / Publishable Key** → `SUPABASE_ANON_KEY` (and `VITE_SUPABASE_ANON_KEY`)
   - *(Optional, backend only)* **Service Role / Secret Key** → `SUPABASE_SERVICE_ROLE_KEY`

Example `.env` snippet:

```env
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_ANON_KEY=your-anon-public-key
VITE_SUPABASE_URL=https://your-project-ref.supabase.co
VITE_SUPABASE_ANON_KEY=your-anon-public-key
```

> **Security Reminder:** `.env` is ignored by `.gitignore`. Never paste real keys into `.env.example` or commit `.env` to GitHub.

---

## Step 4: Verify Connection

Start the backend (`uvicorn app.main:app --reload`) and visit `http://127.0.0.1:8000/health`.
Once your Supabase values are set in `.env`, `/health` will automatically switch from:
- `"storage_mode": "in_memory"` → `"storage_mode": "supabase"`
- `"auth_mode": "dev_bypass"` / `"jwt_required"` → `"auth_mode": "supabase"`
