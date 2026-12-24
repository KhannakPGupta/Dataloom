# Connecting Google Gemini API (100% Free Tier)

Dataloom runs in **Dev Mock Mode** by default (`LLM_PROVIDER=mock`) so you can develop and test everything offline at \$0 cost. When you want live LLM reasoning on any real-world website, follow these 3 quick steps to connect **Google AI Studio's Free Tier** (no credit card required).

---

## Step 1: Create a Free Gemini API Key

1. Open [https://aistudio.google.com/apikey](https://aistudio.google.com/apikey) and sign in with your Google account.
2. Click **Create API key** (no billing account or credit card is needed for the Free Tier).
3. Copy the generated key (starts with `AIza...`).

> **Note:** Your consumer *Google AI Pro* plan covers the Gemini web app and Workspace; developer API keys come from Google AI Studio, which includes a generous Free Tier for fast models like `gemini-2.5-flash`.

---

## Step 2: Add the Key to Your Private `.env` File

1. Copy `.env.example` in the repo root to `.env` (`.env` is already listed in `.gitignore` and will never be committed to GitHub).
2. Update these 3 lines in `.env`:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=AIzaYourActualFreeKeyHere
GEMINI_MODEL=gemini-2.5-flash
```

> **Security:** Your `GEMINI_API_KEY` stays strictly on the Python backend. It is never sent to the Chrome extension or Companion Website.

---

## Step 3: Restart Backend & Verify

1. Restart the backend (`uvicorn app.main:app --reload`).
2. Visit `http://127.0.0.1:8000/health` — you should now see:
   - `"ai_provider": "gemini"`
   - `"mock_mode": false`
3. Both the Companion Website and Chrome Side Panel will automatically update their status badge to **`GEMINI LIVE`** and clearly disclose when sanitized page text is sent to Google Gemini.

To switch back to offline development mode anytime, simply set `LLM_PROVIDER=mock`.

