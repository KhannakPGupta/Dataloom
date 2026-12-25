import { useEffect, useState } from "react";
import {
  Globe,
  RefreshCw,
  Compass,
  PlusCircle,
  Settings,
  X,
  KeyRound,
  Check,
} from "lucide-react";
import {
  api,
  DEFAULT_API_BASE_URL,
  getExtensionSettings,
  saveExtensionSettings,
} from "../shared/api";
import type {
  ActiveTabInfo,
  DatasetSchema,
  ExportFormat,
  ExtensionMessage,
  HealthResponse,
  PageSnapshot,
  TaskSessionState,
} from "../shared/types";
import { PlanPreview } from "./components/PlanPreview";
import { ProgressView } from "./components/ProgressView";
import { ResultsExportView } from "./components/ResultsExportView";

const EXAMPLE_PROMPTS = [
  "Find all agricultural hoses on this website and collect their product names, product codes, diameters, materials, pressure ratings, lengths, and prices.",
  "Find all recipes containing paneer on this website. Collect recipe names, ingredients, quantities, cooking time, servings, and instructions.",
  "Find all upcoming events on this website and collect their titles, dates, venues, and registration links.",
];

export function App() {
  const [apiUrl, setApiUrl] = useState(DEFAULT_API_BASE_URL);
  const [userGeminiKey, setUserGeminiKey] = useState("");
  const [showSettings, setShowSettings] = useState(false);
  const [settingsSaved, setSettingsSaved] = useState(false);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [activeTab, setActiveTab] = useState<ActiveTabInfo | null>(null);

  const [objective, setObjective] = useState("");
  const [task, setTask] = useState<TaskSessionState | null>(null);
  const [forgetNotice, setForgetNotice] = useState<string | null>(null);

  const [busy, setBusy] = useState(false);
  const [wakingUp, setWakingUp] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [booting, setBooting] = useState(true);

  async function refreshActiveTab() {
    try {
      const res = (await chrome.runtime.sendMessage({
        type: "GET_ACTIVE_TAB_INFO",
      } satisfies ExtensionMessage)) as {
        ok: boolean;
        tab?: ActiveTabInfo;
        error?: string;
      };
      if (res?.ok && res.tab) {
        setActiveTab(res.tab);
      } else {
        setActiveTab(null);
      }
    } catch {
      setActiveTab(null);
    }
  }

  async function refreshHealth() {
    const h = await api.health().catch(() => null);
    setHealth(h);
  }

  useEffect(() => {
    (async () => {
      try {
        const stored = await getExtensionSettings();
        setApiUrl(stored.apiBaseUrl);
        setUserGeminiKey(stored.userGeminiKey);
        await Promise.all([refreshActiveTab(), refreshHealth()]);
      } finally {
        setBooting(false);
      }
    })();

    const onMessage = (message: ExtensionMessage) => {
      if (message.type === "TASK_STATE_UPDATED") {
        setTask(message.task);
      } else if (message.type === "LOOP_ERROR") {
        setError(message.message);
      }
    };
    const onTabActivated = () => {
      void refreshActiveTab();
    };
    const onTabUpdated = (_tabId: number, info: chrome.tabs.TabChangeInfo) => {
      if (info.status === "complete" || info.url) {
        void refreshActiveTab();
      }
    };
    chrome.runtime.onMessage.addListener(onMessage);
    chrome.tabs.onActivated.addListener(onTabActivated);
    chrome.tabs.onUpdated.addListener(onTabUpdated);
    return () => {
      chrome.runtime.onMessage.removeListener(onMessage);
      chrome.tabs.onActivated.removeListener(onTabActivated);
      chrome.tabs.onUpdated.removeListener(onTabUpdated);
    };
  }, []);

  async function handleSaveSettings(e: React.FormEvent) {
    e.preventDefault();
    const updated = await saveExtensionSettings({
      apiBaseUrl: apiUrl,
      userGeminiKey,
    });
    setApiUrl(updated.apiBaseUrl);
    setUserGeminiKey(updated.userGeminiKey);
    setSettingsSaved(true);
    await refreshHealth();
    setTimeout(() => {
      setSettingsSaved(false);
      setShowSettings(false);
    }, 600);
  }

  async function handleCreatePlan(e: React.FormEvent) {
    e.preventDefault();
    if (!objective.trim()) return;
    setBusy(true);
    setWakingUp(false);
    setError(null);
    setForgetNotice(null);

    const wakeTimer = setTimeout(() => setWakingUp(true), 3000);
    try {
      const tabRes = (await chrome.runtime.sendMessage({
        type: "GET_ACTIVE_TAB_INFO",
      } satisfies ExtensionMessage)) as {
        ok: boolean;
        tab?: ActiveTabInfo;
        error?: string;
      };
      if (!tabRes?.ok || !tabRes.tab) {
        throw new Error(
          tabRes?.error || "No active webpage tab found. Open a website first."
        );
      }
      setActiveTab(tabRes.tab);

      const originPattern = `${new URL(tabRes.tab.url).origin}/*`;
      const hasAccess = await chrome.permissions.contains({ origins: [originPattern] });
      if (!hasAccess) {
        const granted = await chrome.permissions.request({ origins: [originPattern] });
        if (!granted) {
          throw new Error(
            `Permission to read pages on ${tabRes.tab.domain} was denied.`
          );
        }
      }

      const capRes = (await chrome.runtime.sendMessage({
        type: "CAPTURE_ACTIVE_PAGE",
      } satisfies ExtensionMessage)) as {
        ok: boolean;
        snapshot?: PageSnapshot;
        tab?: ActiveTabInfo;
        error?: string;
      };
      if (!capRes?.ok || !capRes.snapshot) {
        throw new Error(capRes?.error || "Could not analyze the current webpage.");
      }
      if (capRes.tab) setActiveTab(capRes.tab);

      const planned = await api.planResearch(objective.trim(), capRes.snapshot);
      setTask(planned);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create research plan.");
    } finally {
      clearTimeout(wakeTimer);
      setWakingUp(false);
      setBusy(false);
    }
  }

  async function handleApproveAndStart(schema: DatasetSchema) {
    if (!task) return;
    setBusy(true);
    setError(null);
    try {
      await api.updateConfig(task.id, schema);
      const started = await api.startTask(task.id);
      setTask(started.task);

      await chrome.runtime.sendMessage({
        type: "START_RESEARCH_LOOP",
        taskId: started.task.id,
        firstAction: started.next_action,
      } satisfies ExtensionMessage);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start research.");
    } finally {
      setBusy(false);
    }
  }

  async function handlePause() {
    if (!task) return;
    setBusy(true);
    setError(null);
    try {
      await chrome.runtime
        .sendMessage({
          type: "PAUSE_RESEARCH_LOOP",
          taskId: task.id,
        } satisfies ExtensionMessage)
        .catch(() => undefined);
      const updated = await api.pauseTask(task.id).catch(() => null);
      setTask(
        updated || {
          ...task,
          status: "paused",
          notice: "Research paused locally.",
        }
      );
    } finally {
      setBusy(false);
    }
  }

  async function handleResume() {
    if (!task) return;
    setBusy(true);
    setError(null);
    try {
      const resumed = await api.resumeTask(task.id);
      setTask(resumed.task);
      await chrome.runtime.sendMessage({
        type: "RESUME_RESEARCH_LOOP",
        taskId: task.id,
        nextAction: resumed.next_action,
      } satisfies ExtensionMessage);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resume task.");
    } finally {
      setBusy(false);
    }
  }

  async function handleStop() {
    if (!task) return;
    setBusy(true);
    setError(null);
    try {
      await chrome.runtime
        .sendMessage({
          type: "STOP_RESEARCH_LOOP",
          taskId: task.id,
        } satisfies ExtensionMessage)
        .catch(() => undefined);
      const stopped = await api.stopTask(task.id).catch(() => null);
      setTask(
        stopped || {
          ...task,
          status: "stopped",
          notice: "Research stopped. Collected records remain ready for export.",
        }
      );
    } finally {
      setBusy(false);
    }
  }

  async function handleRetryFailed() {
    if (!task) return;
    setBusy(true);
    setError(null);
    try {
      const retried = await api.retryFailed(task.id);
      setTask(retried.task);
      await chrome.runtime.sendMessage({
        type: "RESUME_RESEARCH_LOOP",
        taskId: task.id,
        nextAction: retried.next_action,
      } satisfies ExtensionMessage);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not retry failed pages.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDownload(
    format: ExportFormat,
    filename: string,
    autoForget: boolean
  ) {
    if (!task) return;
    const recordCount = task.records.length;

    // Fetch raw binary bytes directly in the Side Panel and download via Blob URL
    // (avoids base64 memory limits on 1,000-10,000+ row multi-MB Excel workbooks).
    const result = await api.fetchExportBytes(task.id, format, filename, autoForget);
    const blob = new Blob([result.bytes], { type: result.contentType });
    const blobUrl = URL.createObjectURL(blob);

    try {
      await chrome.downloads.download({
        url: blobUrl,
        filename: result.filename,
        saveAs: false,
        conflictAction: "uniquify",
      });
    } finally {
      setTimeout(() => URL.revokeObjectURL(blobUrl), 60_000);
    }

    if (autoForget) {
      await chrome.runtime
        .sendMessage({
          type: "STOP_RESEARCH_LOOP",
          taskId: task.id,
        } satisfies ExtensionMessage)
        .catch(() => undefined);
      setTask(null);
      setObjective("");
      setError(null);
      setForgetNotice(
        `Downloaded ${result.filename} (${recordCount.toLocaleString()} rows) and wiped all prompt & session data from memory.`
      );
    }
  }

  async function handleUpdateCell(recordId: string, colKey: string, value: string) {
    if (!task) return;
    await api.updateRecord(task.id, recordId, { [colKey]: value });
    const latest = await api.getTask(task.id);
    setTask(latest);
  }

  async function handleDeleteRecord(recordId: string) {
    if (!task) return;
    await api.deleteRecord(task.id, recordId);
    const latest = await api.getTask(task.id);
    setTask(latest);
  }

  async function handleForgetAndReset() {
    if (task) {
      await api.clearTask(task.id).catch(() => undefined);
    }
    setTask(null);
    setObjective("");
    setError(null);
  }

  if (booting) {
    return (
      <div className="min-h-screen flex items-center justify-center font-folio italic text-xs text-[#6E685C]">
        Loading Dataloom...
      </div>
    );
  }

  const aiBadgeText = userGeminiKey
    ? "OWN KEY"
    : health
    ? health.mock_mode
      ? "MOCK MODE"
      : "GEMINI LIVE"
    : "OFFLINE";

  const aiBadgeTone = userGeminiKey
    ? "bg-[#264E36]/12 text-[#264E36] border-[#264E36]/35"
    : !health
    ? "bg-[#9E3329]/10 text-[#9E3329] border-[#9E3329]/35"
    : health.mock_mode
    ? "bg-[#B56E2B]/12 text-[#8E521C] border-[#B56E2B]/35"
    : "bg-[#264E36]/12 text-[#264E36] border-[#264E36]/35";

  return (
    <div className="min-h-screen bg-[#F6F1E6] flex flex-col">
      {/* Unified Parchment & Ink Header */}
      <header className="bg-[#FFFDF8] border-b-2 border-[#1F2421] px-3.5 py-2.5 flex items-center justify-between">
        <div>
          <div className="font-folio text-lg font-bold text-[#1F2421] leading-none">
            Dataloom
          </div>
          <div className="font-mono-atlas text-[10px] text-[#6E685C] mt-0.5">
            Zero-Storage Research Agent
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <span
            className={`font-mono-atlas text-[10px] font-semibold px-2 py-0.5 border ${aiBadgeTone}`}
          >
            {aiBadgeText}
          </span>
          <button
            type="button"
            onClick={() => setShowSettings((prev) => !prev)}
            title="Settings (Backend URL & Optional Gemini Key)"
            className="p-1 text-[#6E685C] hover:text-[#1F2421]"
          >
            {showSettings ? (
              <X className="w-4 h-4" />
            ) : (
              <Settings className="w-4 h-4" />
            )}
          </button>
        </div>
      </header>

      {/* Optional Settings Drawer (Backend URL + Optional BYOK Gemini Key) */}
      {showSettings && (
        <form
          onSubmit={handleSaveSettings}
          className="bg-[#FFFDF8] border-b border-[#1F2421] px-3.5 py-3 space-y-2.5"
        >
          <div className="flex items-center justify-between">
            <span className="font-mono-atlas text-[11px] font-bold uppercase text-[#1F2421]">
              Extension Settings
            </span>
            <span className="font-mono-atlas text-[10px] text-[#6E685C]">
              Stored locally only
            </span>
          </div>

          <div>
            <label className="block font-mono-atlas text-[10px] uppercase text-[#6E685C] mb-1">
              Backend URL
            </label>
            <input
              type="url"
              required
              value={apiUrl}
              onChange={(e) => setApiUrl(e.target.value)}
              placeholder={DEFAULT_API_BASE_URL}
              className="ext-input w-full px-2.5 py-1.5 text-xs font-mono-atlas"
            />
          </div>

          <div>
            <label className="flex items-center gap-1 font-mono-atlas text-[10px] uppercase text-[#6E685C] mb-1">
              <KeyRound className="w-3 h-3 text-[#264E36]" />
              Optional: Your Own Gemini API Key
            </label>
            <input
              type="password"
              value={userGeminiKey}
              onChange={(e) => setUserGeminiKey(e.target.value)}
              placeholder="Leave blank to use shared free quota"
              className="ext-input w-full px-2.5 py-1.5 text-xs font-mono-atlas"
            />
            <p className="text-[10px] text-[#6E685C] mt-1">
              Not required. Paste a free key from{" "}
              <a
                href="https://aistudio.google.com/apikey"
                target="_blank"
                rel="noreferrer"
                className="underline text-[#264E36]"
              >
                aistudio.google.com
              </a>{" "}
              only if shared quota is busy.
            </p>
          </div>

          <button
            type="submit"
            className="ext-btn w-full inline-flex items-center justify-center gap-1.5 font-mono-atlas text-[11px] font-semibold uppercase py-1.5"
          >
            {settingsSaved ? (
              <>
                <Check className="w-3.5 h-3.5" /> Saved
              </>
            ) : (
              "Save Settings"
            )}
          </button>
        </form>
      )}

      {/* Active Website Strip */}
      <div className="bg-[#FAF6EC] border-b border-[#C8BFA8] px-3.5 py-1.5 flex items-center justify-between font-mono-atlas text-[11px]">
        <div className="flex items-center gap-1.5 min-w-0 text-[#1F2421]">
          <Globe className="w-3.5 h-3.5 text-[#264E36] shrink-0" />
          <span className="truncate font-semibold">
            {activeTab ? activeTab.domain : "Open a website tab to research"}
          </span>
        </div>
        <button
          type="button"
          onClick={refreshActiveTab}
          title="Refresh active tab"
          className="text-[#6E685C] hover:text-[#1F2421]"
        >
          <RefreshCw className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* Main Content (Zero Login Gate — Opens Straight to Research Prompt) */}
      <main className="flex-1 overflow-y-auto">
        {!task ? (
          <form onSubmit={handleCreatePlan} className="p-3 space-y-3">
            {forgetNotice && (
              <div className="bg-[#264E36]/10 border border-[#264E36]/35 px-3 py-2 text-xs text-[#1E3E2B]">
                {forgetNotice}
              </div>
            )}

            <div className="ext-card p-3 space-y-2.5">
              <label className="block font-folio text-sm font-bold text-[#1F2421]">
                What should Dataloom find on this website?
              </label>
              <textarea
                rows={4}
                required
                value={objective}
                onChange={(e) => setObjective(e.target.value)}
                placeholder="Example: Find all agricultural hoses on this website and collect their product names, product codes, diameters, materials, pressure ratings, lengths, and prices."
                className="ext-input w-full p-2.5 text-xs"
              />

              <div className="space-y-1">
                <div className="font-mono-atlas text-[10px] font-semibold text-[#6E685C] uppercase">
                  Example prompts
                </div>
                <div className="flex flex-wrap gap-1">
                  {["Agricultural Hoses", "Paneer Recipes", "Upcoming Events"].map(
                    (label, idx) => (
                      <button
                        key={label}
                        type="button"
                        onClick={() => setObjective(EXAMPLE_PROMPTS[idx])}
                        className="font-mono-atlas text-[10px] bg-[#FAF6EC] hover:bg-[#EFE8D8] border border-[#D4CBB7] text-[#3B3F39] px-2 py-1 transition"
                      >
                        {label}
                      </button>
                    )
                  )}
                </div>
              </div>
            </div>

            {error && (
              <div className="border border-[#9E3329]/40 bg-[#9E3329]/8 px-3 py-2 text-xs text-[#9E3329]">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={busy || !objective.trim()}
              className="ext-btn w-full inline-flex items-center justify-center gap-2 font-mono-atlas text-xs font-semibold uppercase py-2.5"
            >
              <Compass className="w-4 h-4" />
              {busy
                ? wakingUp
                  ? "Waking Up Free AI Engine..."
                  : "Analyzing Website..."
                : "Analyze Website & Create Plan"}
            </button>

            {wakingUp && (
              <p className="text-[11px] text-center text-[#6E685C]">
                Free cloud server is waking from sleep (~15–25s on first request). Subsequent steps run at full speed.
              </p>
            )}
          </form>
        ) : task.status === "awaiting_approval" ? (
          <PlanPreview
            task={task}
            busy={busy}
            onApproveAndStart={handleApproveAndStart}
            onBack={() => {
              void handleForgetAndReset();
            }}
          />
        ) : (
          <div className="p-3 space-y-3">
            {error && (
              <div className="border border-[#9E3329]/40 bg-[#9E3329]/8 px-3 py-2 text-xs text-[#9E3329]">
                {error}
              </div>
            )}

            <ProgressView
              task={task}
              busy={busy}
              onPause={handlePause}
              onResume={handleResume}
              onStop={handleStop}
              onRetryFailed={handleRetryFailed}
            />

            <ResultsExportView
              task={task}
              onDownload={handleDownload}
              onUpdateCell={handleUpdateCell}
              onDeleteRecord={handleDeleteRecord}
            />

            {task.status !== "running" && (
              <button
                type="button"
                onClick={() => {
                  void handleForgetAndReset();
                }}
                className="w-full inline-flex items-center justify-center gap-1.5 border border-[#1F2421] bg-[#FFFDF8] hover:bg-[#EFE8D8] text-[#1F2421] font-mono-atlas text-xs font-semibold uppercase py-2"
              >
                <PlusCircle className="w-3.5 h-3.5" /> Forget Data & Start New Task
              </button>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
