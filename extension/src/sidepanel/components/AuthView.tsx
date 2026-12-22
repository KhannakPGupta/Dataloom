import { useState } from "react";
import { api, saveApiBaseUrl, saveAuthSession } from "../../shared/api";
import type { UserProfile } from "../../shared/types";

interface AuthViewProps {
  initialApiUrl: string;
  onAuthenticated: (user: UserProfile) => void;
}

export function AuthView({ initialApiUrl, onAuthenticated }: AuthViewProps) {
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [apiUrl, setApiUrl] = useState(initialApiUrl);
  const [showServerConfig, setShowServerConfig] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await saveApiBaseUrl(apiUrl);
      const auth =
        mode === "signup"
          ? await api.signup(email.trim(), password, displayName)
          : await api.login(email.trim(), password);
      await saveAuthSession(auth);
      onAuthenticated(auth.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="p-3.5 space-y-3">
      <div className="border border-[#1F2421] bg-[#FAF6EC] p-4 shadow-[4px_4px_0px_#D4CBB7]">
        <div className="grid grid-cols-2 mb-4 border border-[#1F2421] bg-[#FFFDF8] p-0.5 font-mono-atlas text-[11px]">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            className={`py-1.5 font-semibold transition ${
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
            className={`py-1.5 font-semibold transition ${
              mode === "signup"
                ? "bg-[#1F2421] text-[#FFFDF8]"
                : "text-[#4A4E47] hover:text-[#1F2421]"
            }`}
          >
            CREATE ACCOUNT
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          {mode === "signup" && (
            <div>
              <label className="block font-mono-atlas text-[10px] uppercase text-[#4A4E47] mb-1">
                Display Name
              </label>
              <input
                type="text"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Your name"
                className="ext-input w-full px-3 py-2 text-xs"
              />
            </div>
          )}

          <div>
            <label className="block font-mono-atlas text-[10px] uppercase text-[#4A4E47] mb-1">
              Email
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="ext-input w-full px-3 py-2 text-xs"
            />
          </div>

          <div>
            <label className="block font-mono-atlas text-[10px] uppercase text-[#4A4E47] mb-1">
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
              className="ext-input w-full px-3 py-2 text-xs"
            />
          </div>

          {error && (
            <div className="border border-[#9E3329]/40 bg-[#9E3329]/8 px-3 py-2 text-xs text-[#9E3329]">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="ext-btn w-full font-mono-atlas text-xs font-semibold uppercase py-2.5"
          >
            {loading
              ? "Please wait..."
              : mode === "signup"
              ? "Create Free Account"
              : "Sign In to Dataloom"}
          </button>
        </form>

        <div className="mt-4 pt-3 border-t border-[#D4CBB7]">
          <button
            type="button"
            onClick={() => setShowServerConfig((v) => !v)}
            className="font-mono-atlas text-[11px] text-[#6E685C] hover:text-[#264E36] font-medium"
          >
            {showServerConfig ? "Hide" : "Configure"} Backend URL
          </button>
          {showServerConfig && (
            <div className="mt-2">
              <input
                type="url"
                value={apiUrl}
                onChange={(e) => setApiUrl(e.target.value)}
                placeholder="http://127.0.0.1:8000"
                className="ext-input w-full px-2.5 py-1.5 text-xs font-mono-atlas"
              />
              <p className="text-[11px] text-[#6E685C] mt-1">
                Default is local FastAPI (`http://127.0.0.1:8000`). Update when deployed.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
