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
    <div className="space-y-6 pb-2">
      <div className="border-b-2 border-[#1F2421] pb-4">
        <h1 className="font-folio text-3xl font-bold text-[#1F2421]">
          Settings &amp; Privacy
        </h1>
        <p className="text-sm text-[#4A4E47] mt-1">
          Manage your profile, data retention preferences, and account ownership.
        </p>
      </div>

      {/* Symmetric Two-Column Top Row */}
      <div className="grid lg:grid-cols-2 gap-6 items-stretch">
        {/* Profile & Retention */}
        <form
          onSubmit={handleSave}
          className="border border-[#1F2421] bg-[#FAF6EC] p-5 flex flex-col justify-between gap-4"
        >
          <div className="space-y-4">
            <div className="font-mono-atlas text-xs font-bold uppercase tracking-wider text-[#264E36]">
              Profile &amp; Data Retention
            </div>

            <div>
              <label className="block font-mono-atlas text-[11px] uppercase text-[#4A4E47] mb-1">
                Email (read-only)
              </label>
              <input
                type="email"
                disabled
                value={user.email}
                className="w-full border border-[#D4CBB7] bg-[#EFE8D8] px-3 py-2 text-sm text-[#6E685C]"
              />
            </div>

            <div>
              <label className="block font-mono-atlas text-[11px] uppercase text-[#4A4E47] mb-1">
                Display Name
              </label>
              <input
                type="text"
                required
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                className="atlas-input w-full px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label className="block font-mono-atlas text-[11px] uppercase text-[#4A4E47] mb-1">
                History Retention (days)
              </label>
              <input
                type="number"
                min={1}
                max={3650}
                value={retentionDays}
                onChange={(e) => setRetentionDays(Number(e.target.value) || 90)}
                className="atlas-input w-36 px-3 py-2 text-sm font-mono-atlas"
              />
            </div>

            {savedNotice && (
              <div className="border border-[#264E36]/40 bg-[#264E36]/10 px-3 py-2 text-xs text-[#264E36]">
                {savedNotice}
              </div>
            )}
            {error && (
              <div className="border border-[#9E3329]/40 bg-[#9E3329]/8 px-3 py-2 text-xs text-[#9E3329]">
                {error}
              </div>
            )}
          </div>

          <button
            type="submit"
            disabled={saving}
            className="atlas-btn inline-flex items-center justify-center gap-1.5 px-4 py-2.5 font-mono-atlas text-xs font-semibold uppercase"
          >
            <Save className="w-3.5 h-3.5" />
            {saving ? "Saving..." : "Save Changes"}
          </button>
        </form>

        {/* Privacy & Processing Disclosure */}
        <div className="folio-card p-5 flex flex-col justify-between gap-4">
          <div className="space-y-4">
            <div className="flex items-center gap-2 font-mono-atlas text-xs font-bold uppercase tracking-wider text-[#1F2421]">
              <Shield className="w-4 h-4 text-[#264E36]" />
              Privacy &amp; Processing Disclosure
            </div>
            <ul className="text-xs text-[#4A4E47] space-y-3 list-disc pl-5 leading-relaxed">
              <li>
                <strong>Local Excel First:</strong> Exports download directly to your
                computer. Workbooks are stored in your account only when you choose to
                save them for Continue-Later access.
              </li>
              <li>
                <strong>Zero Browsing History Collection:</strong> The Chrome Side Panel
                only reads the active tab when you explicitly start a research task.
              </li>
              <li>
                <strong>Respectful Automation:</strong> Dataloom never bypasses CAPTCHAs,
                logins, or paywalls and gives you live Pause, Stop, and Retry controls.
              </li>
            </ul>
          </div>

          <div className="folio-inset p-3 font-mono-atlas text-[11px] text-[#4A4E47] space-y-1">
            <div>
              <span className="font-bold text-[#1F2421]">BACKEND:</span>{" "}
              {getApiBaseUrl()}
            </div>
            <div>
              <span className="font-bold text-[#1F2421]">MODE:</span>{" "}
              {health
                ? `${health.mock_mode ? "Dev Mock Mode" : "Gemini Live"} · ${health.storage_mode}`
                : "offline"}
            </div>
          </div>
        </div>
      </div>

      {/* Full-Width Danger Zone */}
      <div className="border border-[#9E3329] bg-[#9E3329]/6 p-5 space-y-3">
        <div className="font-mono-atlas text-xs font-bold uppercase tracking-wider text-[#9E3329]">
          Permanent Account Deletion
        </div>
        <p className="text-xs text-[#5E231D] leading-relaxed">
          Permanently deletes your account along with all saved Excel workbooks,
          templates, and research history. This action cannot be undone.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="email"
            value={confirmEmail}
            onChange={(e) => setConfirmEmail(e.target.value)}
            placeholder={`Type ${user.email} to confirm`}
            className="atlas-input flex-1 min-w-[220px] px-3 py-2 text-xs font-mono-atlas"
          />
          <button
            type="button"
            disabled={
              deleting ||
              confirmEmail.trim().toLowerCase() !== user.email.toLowerCase()
            }
            onClick={() => void handleDeleteAccount()}
            className="inline-flex items-center gap-1.5 bg-[#9E3329] hover:bg-[#7E271F] disabled:opacity-40 px-4 py-2 font-mono-atlas text-xs font-semibold uppercase text-[#FFFDF8]"
          >
            <Trash2 className="w-3.5 h-3.5" />
            {deleting ? "Deleting..." : "Delete Account"}
          </button>
        </div>
      </div>
    </div>
  );
}
