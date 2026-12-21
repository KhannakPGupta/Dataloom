import { useState } from "react";
import { Save, Shield, Trash2 } from "lucide-react";
import { getApiBaseUrl, webApi } from "../lib/api";
import type { HealthResponse, UserProfile } from "../lib/types";

interface SettingsTabProps {
  user: UserProfile;
  health: HealthResponse | null;
  onUserUpdated: (user: UserProfile) => void;
  onAccountDeleted: () => void;
}

export function SettingsTab({
  user,
  health,
  onUserUpdated,
  onAccountDeleted,
}: SettingsTabProps) {
  const [displayName, setDisplayName] = useState(user.display_name);
  const [retentionDays, setRetentionDays] = useState(user.retention_days);
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);
  const [confirmEmail, setConfirmEmail] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setSavedNotice(null);
    setError(null);
    try {
      const updated = await webApi.updateProfile({
        display_name: displayName.trim(),
        retention_days: retentionDays,
      });
      onUserUpdated(updated);
      setSavedNotice("Settings saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save settings.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteAccount() {
    if (confirmEmail.trim().toLowerCase() !== user.email.toLowerCase()) return;
    setDeleting(true);
    setError(null);
    try {
      await webApi.deleteAccount();
      onAccountDeleted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete account.");
      setDeleting(false);
    }
  }

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Settings & Privacy</h1>
        <p className="text-sm text-slate-500 mt-1">
          Manage your profile, data retention preferences, and account ownership.
        </p>
      </div>

      {/* Profile & Retention */}
      <form
        onSubmit={handleSave}
        className="rounded-2xl bg-white border border-slate-200 p-6 shadow-xs space-y-4"
      >
        <h2 className="text-sm font-bold text-slate-900 uppercase tracking-wide">
          Profile & Retention
        </h2>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">
            Email (read-only)
          </label>
          <input
            type="email"
            disabled
            value={user.email}
            className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-500"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">
            Display Name
          </label>
          <input
            type="text"
            required
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">
            History Retention Window (days)
          </label>
          <input
            type="number"
            min={1}
            max={3650}
            value={retentionDays}
            onChange={(e) => setRetentionDays(Number(e.target.value) || 90)}
            className="w-36 rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        {savedNotice && (
          <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-3 py-2 text-xs text-emerald-800">
            {savedNotice}
          </div>
        )}
        {error && (
          <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
            {error}
          </div>
        )}

        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 px-4 py-2.5 text-sm font-semibold text-white"
        >
          <Save className="w-4 h-4" />
          {saving ? "Saving..." : "Save Changes"}
        </button>
      </form>

      {/* Privacy & Architecture Transparency */}
      <div className="rounded-2xl bg-white border border-slate-200 p-6 shadow-xs space-y-3">
        <div className="flex items-center gap-2">
          <Shield className="w-4 h-4 text-indigo-600" />
          <h2 className="text-sm font-bold text-slate-900 uppercase tracking-wide">
            Privacy & Processing Transparency
          </h2>
        </div>
        <ul className="text-xs text-slate-600 space-y-2 list-disc pl-5 leading-relaxed">
          <li>
            <strong>Local Excel First:</strong> Exports download directly to your
            computer. Excel workbooks are saved to your account only when you explicitly
            choose to save them for Continue-Later access.
          </li>
          <li>
            <strong>Zero Browsing History Collection:</strong> The Chrome extension only
            reads the active tab when you launch a research task.
          </li>
          <li>
            <strong>Active Backend:</strong>{" "}
            <code className="text-slate-800">{getApiBaseUrl()}</code> (
            {health
              ? `${health.mock_mode ? "Dev Mock Mode" : "Gemini Live"} • ${health.storage_mode}`
              : "offline"}
            )
          </li>
        </ul>
      </div>

      {/* Permanent Account Deletion */}
      <div className="rounded-2xl bg-rose-50 border border-rose-200 p-6 space-y-3">
        <h2 className="text-sm font-bold text-rose-900 uppercase tracking-wide">
          Danger Zone — Delete Account
        </h2>
        <p className="text-xs text-rose-800 leading-relaxed">
          Permanently deletes your Dataloom account along with all saved Excel workbooks,
          templates, and research history. This action cannot be undone.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="email"
            value={confirmEmail}
            onChange={(e) => setConfirmEmail(e.target.value)}
            placeholder={`Type ${user.email} to confirm`}
            className="flex-1 min-w-[220px] rounded-lg border border-rose-300 bg-white px-3 py-2 text-xs"
          />
          <button
            type="button"
            disabled={
              deleting ||
              confirmEmail.trim().toLowerCase() !== user.email.toLowerCase()
            }
            onClick={() => void handleDeleteAccount()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 disabled:opacity-40 px-4 py-2 text-xs font-semibold text-white"
          >
            <Trash2 className="w-3.5 h-3.5" />
            {deleting ? "Deleting..." : "Permanently Delete Account"}
          </button>
        </div>
      </div>
    </div>
  );
}
