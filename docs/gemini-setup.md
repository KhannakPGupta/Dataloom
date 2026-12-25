# Connecting Google Gemini API (100% Free Tier)

Dataloom runs in **Dev Mock Mode** by default (`LLM_PROVIDER=mock`) so you can develop and test everything offline at \$0 cost. When you want live AI reasoning on any real-world website, follow these 3 quick steps to connect **Google AI Studio's Free Tier** (no credit card required).

---

## Step 1: Create a Free Gemini API Key

1. Open [https://aistudio.google.com/apikey](https://aistudio.google.com/apikey) and sign in with your Google account.
2. Click **Create API key** (no billing account or credit card is needed for the Free Tier).
3. Copy the generated key (starts with `AIza...`).

> **Note:** Your consumer *Google AI Pro* subscription covers the Gemini web app and Workspace; developer API keys come from Google AI Studio, which includes a \$0 Free Tier for fast models like `gemini-3.5-flash-lite`. Because Dataloom's Hybrid Blueprint engine only uses **~3–4 Gemini calls per entire multi-thousand-row website**, a single free key handles heavy usage easily.

---

## Step 2: Add the Key to Your Private `.env` File (or Render Environment Variables)

1. Copy `.env.example` in the repo root to `.env` (`.env` is listed in `.gitignore` and is never committed to GitHub).
2. Update these 3 lines in `.env`:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=AIzaYourActualFreeKeyHere
GEMINI_MODEL=gemini-3.5-flash-lite
```

> **Security:** Your `GEMINI_API_KEY` stays strictly on the stateless Python backend — it is never bundled into the Chrome extension. Users can also optionally paste their own free key inside the extension's Settings gear if your shared quota is ever busy.

---

## Step 3: Restart Backend & Verify

1. Restart the backend (`uvicorn app.main:app --reload`).
2. Visit `http://127.0.0.1:8000/health` — you should see:
   - `"ai_provider": "gemini"`
   - `"mock_mode": false`
   - `"storage_mode": "ephemeral_memory"`
3. The Chrome Side Panel automatically updates its status badge to **`GEMINI LIVE`**.

To switch back to offline development mode anytime, set `LLM_PROVIDER=mock`.
