# Database & Free Deployment Guide (SQLite Locally → Neon Postgres Online)

Dataloom is designed to cost **\$0** both while developing locally and when deployed to the web — with **zero 7-day manual project pausing**.

---

## How Storage Works in Dataloom

Dataloom separates **lightweight account data** from **extracted research records**:

1. **Lightweight Persistent Database (SQLite locally / Neon Postgres when deployed):**
   - Stores only `users` (email, securely hashed password, preferences), `templates` (saved reusable prompts/column layouts), and `research_history` (small metadata summaries: website, prompt, status, record count, exported filename).
   - Because extracted spreadsheet rows are **not** hoarded on the server, database usage stays tiny (well inside Neon's free 0.5 GB tier).
2. **Ephemeral Research Sessions + Local Excel Downloads:**
   - Extracted records stay only in the active session while you review, clean, and download your `.xlsx` / `.csv` / `.json` file directly to your computer.

---

## Local Development (Zero Setup)

Out of the box, Dataloom uses a local SQLite file (`backend/dataloom.db`, ignored by Git):

```env
DATABASE_URL=sqlite:///./dataloom.db
JWT_SECRET_KEY=any-long-random-string-for-local-dev
```

Tables are created automatically when the backend starts — no database server installation required.

---

## Deploying Online for \$0 (Recommended Free Stack)

| Part | Free Host | Notes |
| :--- | :--- | :--- |
| **Database** | **Neon Postgres** (`neon.tech`) | 0.5 GB free, no credit card, **auto-wakes in ~0.5s** (never requires manual 7-day unpausing). |
| **Python Backend** | **Render** or **Koyeb** Free Tier | Connects to Neon via `DATABASE_URL`. |
| **Companion Website** | **Vercel** Free Tier | Auto-deploys from GitHub, always on, global CDN. |
| **AI Engine** | **Google AI Studio** Free Tier | Set `LLM_PROVIDER=gemini` and `GEMINI_API_KEY` on your backend host only. |

### Switching to Neon Postgres on Deploy

1. Create a free project at [https://neon.tech](https://neon.tech) (no credit card required).
2. Copy the PostgreSQL connection string from the Neon dashboard.
3. Set these environment variables on your backend host (Render / Koyeb):
   ```env
   APP_ENV=production
   DATABASE_URL=postgresql://user:password@ep-xxxx.region.aws.neon.tech/neondb?sslmode=require
   JWT_SECRET_KEY=<generate-a-64-char-random-secret>
   LLM_PROVIDER=gemini
   GEMINI_API_KEY=<your-google-ai-studio-key>
   CORS_ALLOWED_ORIGINS=https://your-dataloom-site.vercel.app
   ```
4. Dataloom automatically normalizes `postgresql://` to `postgresql+psycopg://` and creates tables on startup!
