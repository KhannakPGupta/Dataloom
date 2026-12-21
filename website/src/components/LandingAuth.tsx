import { useState } from "react";
import {
  FileSpreadsheet,
  Compass,
  ShieldCheck,
  Chrome,
  Sparkles,
  ArrowRight,
} from "lucide-react";
import { setStoredToken, webApi } from "../lib/api";
import type { HealthResponse, UserProfile } from "../lib/types";

interface LandingAuthProps {
  health: HealthResponse | null;
  onAuthenticated: (user: UserProfile) => void;
}

export function LandingAuth({ health, onAuthenticated }: LandingAuthProps) {
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const auth =
        mode === "signup"
          ? await webApi.signup(email.trim(), password, displayName)
          : await webApi.login(email.trim(), password);
      setStoredToken(auth.access_token);
      onAuthenticated(auth.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-950 via-slate-900 to-slate-950 text-white">
      {/* Top Navbar */}
      <header className="max-w-6xl mx-auto px-6 py-5 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-indigo-500 flex items-center justify-center font-bold text-lg shadow-lg shadow-indigo-500/30">
            D
          </div>
          <div>
            <div className="font-bold text-lg leading-none">Dataloom</div>
            <div className="text-xs text-slate-400">
              Autonomous Website Research Agent
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3 text-xs">
          {health ? (
            <span
              className={`px-3 py-1 rounded-full font-semibold border ${
                health.mock_mode
                  ? "bg-amber-400/10 text-amber-200 border-amber-400/30"
                  : "bg-emerald-400/10 text-emerald-200 border-emerald-400/30"
              }`}
            >
              Backend Online • {health.mock_mode ? "Dev Mock Mode" : "Gemini Live"}
            </span>
          ) : (
            <span className="px-3 py-1 rounded-full bg-rose-500/10 text-rose-200 border border-rose-500/30">
              Start Backend (`uvicorn app.main:app`)
            </span>
          )}
        </div>
      </header>

      {/* Main Split Hero + Auth Card */}
      <main className="max-w-6xl mx-auto px-6 py-12 grid lg:grid-cols-12 gap-12 items-center">
        <div className="lg:col-span-7 space-y-7">
          <div className="inline-flex items-center gap-2 rounded-full bg-indigo-500/15 border border-indigo-400/30 px-3.5 py-1.5 text-xs font-medium text-indigo-200">
            <Sparkles className="w-3.5 h-3.5" />
            The user asks. Dataloom researches. Excel is ready.
          </div>

          <h1 className="text-4xl sm:text-5xl font-extrabold tracking-tight leading-tight">
            Turn any natural-language research goal into a{" "}
            <span className="text-indigo-400">clean Excel workbook</span>.
          </h1>

          <p className="text-slate-300 text-base leading-relaxed max-w-2xl">
            Dataloom is not a brittle single-page scraper. Open the Chrome Side Panel on
            any website, describe what you want to collect, and Dataloom plans the search,
            navigates across listings and detail pages, removes duplicates, and downloads
            a formatted <code className="text-indigo-300">.xlsx</code> directly to your
            computer — with optional saved workbooks you can continue later.
          </p>

          <div className="grid sm:grid-cols-3 gap-4 pt-2">
            <FeatureCard
              icon={<Compass className="w-5 h-5 text-indigo-400" />}
              title="Autonomous Exploration"
              text="Uses site search, pagination, and detail pages dynamically for any topic."
            />
            <FeatureCard
              icon={<FileSpreadsheet className="w-5 h-5 text-emerald-400" />}
              title="Polished Excel Output"
              text="Frozen headers, auto-filters, clickable URLs, and Continue-Later workbooks."
            />
            <FeatureCard
              icon={<ShieldCheck className="w-5 h-5 text-sky-400" />}
              title="Privacy & Control"
              text="Pause/stop anytime, page limits, never bypasses logins or CAPTCHAs."
            />
          </div>

          <div className="rounded-xl bg-white/5 border border-white/10 p-4 flex items-start gap-3 text-xs text-slate-300">
            <Chrome className="w-5 h-5 text-indigo-400 shrink-0 mt-0.5" />
            <div>
              <span className="font-semibold text-white">Chrome Side Panel Extension:</span>{" "}
              Load <code className="text-indigo-200">extension/dist</code> via{" "}
              <code className="text-indigo-200">chrome://extensions</code> (Developer Mode),
              sign in with the same account you create here, and all saved workbooks,
              history, and templates sync automatically.
            </div>
          </div>
        </div>

        {/* Auth Card */}
        <div className="lg:col-span-5">
          <div className="rounded-2xl bg-white text-slate-900 p-6 sm:p-7 shadow-2xl border border-slate-200">
            <div className="flex gap-2 mb-6 bg-slate-100 p-1 rounded-xl">
              <button
                type="button"
                onClick={() => {
                  setMode("login");
                  setError(null);
                }}
                className={`flex-1 py-2 text-sm font-semibold rounded-lg transition ${
                  mode === "login"
                    ? "bg-white text-slate-900 shadow-xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("signup");
                  setError(null);
                }}
                className={`flex-1 py-2 text-sm font-semibold rounded-lg transition ${
                  mode === "signup"
                    ? "bg-white text-slate-900 shadow-xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Create Account
              </button>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === "signup" && (
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                    Display Name
                  </label>
                  <input
                    type="text"
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="Alex Researcher"
                    className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>
              )}

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  Email Address
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  Password{" "}
                  {mode === "signup" && (
                    <span className="text-slate-400 font-normal">(min 8 characters)</span>
                  )}
                </label>
                <input
                  type="password"
                  required
                  minLength={mode === "signup" ? 8 : 1}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>

              {error && (
                <div className="rounded-lg bg-rose-50 border border-rose-200 px-3.5 py-2.5 text-xs text-rose-700">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-semibold py-3 transition shadow-sm"
              >
                {loading
                  ? "Signing in..."
                  : mode === "signup"
                  ? "Create Free Workspace"
                  : "Open My Workspace"}
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>

            <p className="text-[11px] text-slate-500 text-center mt-5">
              Your saved Excel workbooks, templates, and research history remain strictly
              private to your account.
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}

function FeatureCard({
  icon,
  title,
  text,
}: {
  icon: React.ReactNode;
  title: string;
  text: string;
}) {
  return (
    <div className="rounded-xl bg-white/5 border border-white/10 p-4 space-y-2">
      {icon}
      <div className="text-sm font-semibold text-white">{title}</div>
      <p className="text-xs text-slate-400 leading-relaxed">{text}</p>
    </div>
  );
}
