import { useState } from "react";
import { Chrome, ArrowRight, Compass, FileSpreadsheet, ShieldCheck } from "lucide-react";
import { setStoredToken, webApi } from "../lib/api";
import type { HealthResponse, UserProfile } from "../lib/types";
import { ExpeditionMap } from "./ExpeditionMap";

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
    <div className="min-h-screen p-4 sm:p-6 lg:p-8 flex items-center justify-center">
      <div className="w-full max-w-6xl folio-frame p-6 sm:p-9 space-y-8">
        {/* Clean Symmetric Header */}
        <header className="border-b-2 border-[#1F2421] pb-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-baseline gap-3">
            <h1 className="font-folio text-3xl sm:text-4xl font-bold tracking-tight text-[#1F2421]">
              Dataloom
            </h1>
            <span className="font-folio italic text-sm text-[#4A4E47] hidden sm:inline">
              “The user asks. Dataloom researches. Excel is ready.”
            </span>
          </div>

          <div className="font-mono-atlas text-[11px] uppercase tracking-wider">
            {health ? (
              <span className="text-[#264E36] font-semibold">
                ● BACKEND ONLINE · {health.mock_mode ? "DEV MOCK MODE" : "GEMINI LIVE"}
              </span>
            ) : (
              <span className="text-[#9E3329] font-semibold">
                ○ BACKEND OFFLINE (127.0.0.1:8000)
              </span>
            )}
          </div>
        </header>

        {/* Symmetric Two-Column Split: Equal Height Top & Bottom */}
        <section className="grid lg:grid-cols-12 gap-8 items-stretch">
          {/* Left Column */}
          <div className="lg:col-span-7 flex flex-col justify-between gap-5">
            <div className="space-y-3">
              <div className="font-mono-atlas text-xs uppercase tracking-wider text-[#B56E2B] font-semibold">
                Autonomous Website Research &amp; Data Collection
              </div>
              <h2 className="font-folio text-3xl sm:text-4xl leading-[1.12] text-[#1F2421]">
                Describe what you want to find. Get a{" "}
                <span className="italic text-[#264E36]">clean Excel workbook.</span>
              </h2>
              <p className="text-sm text-[#4A4E47] leading-relaxed">
                Open the Chrome Side Panel on any website, enter your goal in natural
                language, and Dataloom plans the search, visits detail pages, filters out
                unrelated results, deduplicates records, and downloads a formatted{" "}
                <span className="font-mono-atlas text-xs px-1.5 py-0.5 bg-[#EFE8D8] border border-[#D4CBB7]">
                  .xlsx
                </span>{" "}
                directly to your computer.
              </p>
            </div>

            <ExpeditionMap />
          </div>

          {/* Right Column: Stretched Flush with Left Column */}
          <div className="lg:col-span-5 flex flex-col justify-between gap-5">
            <div className="border border-[#1F2421] bg-[#FAF6EC] p-6 flex-1 flex flex-col justify-between gap-5 shadow-[5px_5px_0px_#D4CBB7]">
              <div className="space-y-5">
                <div className="border-b border-[#D4CBB7] pb-3">
                  <div className="font-mono-atlas text-[11px] uppercase tracking-wider text-[#B56E2B] font-semibold">
                    Account Access
                  </div>
                  <h3 className="font-folio text-2xl font-bold text-[#1F2421] mt-0.5">
                    {mode === "login" ? "Sign In to Workspace" : "Create Free Account"}
                  </h3>
                </div>

                <div className="grid grid-cols-2 border border-[#1F2421] bg-[#FFFDF8] p-0.5 font-mono-atlas text-xs">
                  <button
                    type="button"
                    onClick={() => {
                      setMode("login");
                      setError(null);
                    }}
                    className={`py-2 font-semibold transition ${
                      mode === "login"
                        ? "bg-[#1F2421] text-[#FFFDF8]"
                        : "text-[#4A4E47] hover:text-[#1F2421]"
                    }`}
                  >
                    SIGN IN
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setMode("signup");
                      setError(null);
                    }}
                    className={`py-2 font-semibold transition ${
                      mode === "signup"
                        ? "bg-[#1F2421] text-[#FFFDF8]"
                        : "text-[#4A4E47] hover:text-[#1F2421]"
                    }`}
                  >
                    CREATE ACCOUNT
                  </button>
                </div>

                <form onSubmit={handleSubmit} className="space-y-4">
                  {mode === "signup" && (
                    <div>
                      <label className="block font-mono-atlas text-[11px] uppercase tracking-wider text-[#4A4E47] mb-1.5">
                        Display Name
                      </label>
                      <input
                        type="text"
                        value={displayName}
                        onChange={(e) => setDisplayName(e.target.value)}
                        placeholder="Your name"
                        className="atlas-input w-full px-3.5 py-2.5 text-sm"
                      />
                    </div>
                  )}

                  <div>
                    <label className="block font-mono-atlas text-[11px] uppercase tracking-wider text-[#4A4E47] mb-1.5">
                      Email Address
                    </label>
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="you@example.com"
                      className="atlas-input w-full px-3.5 py-2.5 text-sm"
                    />
                  </div>

                  <div>
                    <label className="block font-mono-atlas text-[11px] uppercase tracking-wider text-[#4A4E47] mb-1.5">
                      Password{" "}
                      {mode === "signup" && (
                        <span className="text-[#6E685C] normal-case">(min 8 chars)</span>
                      )}
                    </label>
                    <input
                      type="password"
                      required
                      minLength={mode === "signup" ? 8 : 1}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••"
                      className="atlas-input w-full px-3.5 py-2.5 text-sm"
                    />
                  </div>

                  {error && (
                    <div className="border border-[#9E3329]/40 bg-[#9E3329]/8 px-3.5 py-2.5 text-xs text-[#9E3329]">
                      {error}
                    </div>
                  )}

                  <button
                    type="submit"
                    disabled={loading}
                    className="atlas-btn w-full inline-flex items-center justify-center gap-2 py-3 font-mono-atlas text-xs font-semibold tracking-wider uppercase"
                  >
                    {loading
                      ? "VERIFYING..."
                      : mode === "signup"
                      ? "CREATE FREE ACCOUNT"
                      : "OPEN WORKSPACE"}
                    <ArrowRight className="w-4 h-4" />
                  </button>
                </form>
              </div>

              <p className="font-mono-atlas text-[11px] text-[#6E685C] leading-relaxed border-t border-[#D4CBB7] pt-3">
                Sign in with this same account inside the Chrome Side Panel to sync your
                saved Excel workbooks, research history, and templates.
              </p>
            </div>

            {/* Chrome Side Panel Note */}
            <div className="folio-inset p-4 flex items-start gap-3 text-xs text-[#4A4E47]">
              <Chrome className="w-4 h-4 text-[#264E36] shrink-0 mt-0.5" />
              <div className="leading-relaxed">
                <span className="font-mono-atlas font-bold text-[#1F2421] uppercase">
                  Chrome Side Panel:
                </span>{" "}
                Load{" "}
                <code className="font-mono-atlas bg-[#FFFDF8] px-1 border border-[#D4CBB7]">
                  extension/dist
                </code>{" "}
                via <code className="font-mono-atlas">chrome://extensions</code> (Developer
                Mode) to research live websites and download Excel files locally.
              </div>
            </div>
          </div>
        </section>

        {/* Symmetric 3-Column Feature Strip */}
        <section className="grid md:grid-cols-3 border-t-2 border-b border-[#1F2421] divide-y md:divide-y-0 md:divide-x divide-[#D4CBB7]">
          <div className="py-5 md:pr-6 space-y-1.5">
            <div className="flex items-center gap-2 font-mono-atlas text-[11px] uppercase tracking-wider text-[#B56E2B] font-bold">
              <Compass className="w-3.5 h-3.5" /> General-Purpose Discovery
            </div>
            <h3 className="font-folio text-lg font-bold text-[#1F2421]">
              Any Website. Any Objective.
            </h3>
            <p className="text-xs text-[#4A4E47] leading-relaxed">
              Dynamically infers research plans and spreadsheet columns from natural
              language — products, recipes, events, or research papers — with zero
              hardcoded templates.
            </p>
          </div>

          <div className="py-5 md:px-6 space-y-1.5">
            <div className="flex items-center gap-2 font-mono-atlas text-[11px] uppercase tracking-wider text-[#264E36] font-bold">
              <FileSpreadsheet className="w-3.5 h-3.5" /> Saved Excel Workbooks
            </div>
            <h3 className="font-folio text-lg font-bold text-[#1F2421]">
              Continue Across Websites
            </h3>
            <p className="text-xs text-[#4A4E47] leading-relaxed">
              Download formatted <code className="font-mono-atlas">.xlsx</code> files
              directly to your PC, and optionally save them to your account to append
              deduplicated rows from other sites later.
            </p>
          </div>

          <div className="py-5 md:pl-6 space-y-1.5">
            <div className="flex items-center gap-2 font-mono-atlas text-[11px] uppercase tracking-wider text-[#1F2421] font-bold">
              <ShieldCheck className="w-3.5 h-3.5" /> Privacy &amp; User Control
            </div>
            <h3 className="font-folio text-lg font-bold text-[#1F2421]">
              Always Under Your Control
            </h3>
            <p className="text-xs text-[#4A4E47] leading-relaxed">
              Configurable page and time limits, Pause/Stop/Retry controls, never invents
              missing values, and automatically pauses at CAPTCHAs or login walls.
            </p>
          </div>
        </section>
      </div>
    </div>
  );
}
