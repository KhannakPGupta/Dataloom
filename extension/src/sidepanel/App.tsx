import { useEffect, useState } from "react";
import {
  RefreshCw,
  Settings,
  X,
  KeyRound,
  Check,
  Sparkles,
  RotateCcw,
  ChevronDown,
  ChevronUp,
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
import { DataloomLogo } from "./components/DataloomLogo";
import { PlanPreview } from "./components/PlanPreview";
import { ProgressView } from "./components/ProgressView";
import { ResultsExportView } from "./components/ResultsExportView";

export function App() {
  const [apiUrl, setApiUrl] = useState(DEFAULT_API_BASE_URL);
  const [userGeminiKey, setUserGeminiKey] = useState("");
  const [showSettings, setShowSettings] = useState(false);
  const [showAdvancedSettings, setShowAdvancedSettings] = useState(false);
  const [settingsSaved, setSettingsSaved] = useState(false);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [activeTab, setActiveTab] = useState<ActiveTabInfo | null>(null);

  const [objective, setObjective] = useState("");
  const [task, setTask] = useState<TaskSessionState | null>(null);
  const [activityNote, setActivityNote] = useState<string | null>(null);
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
        if (message.lastAction?.reason) {
          setActivityNote(message.lastAction.reason);
        }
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
      setActivityNote(started.next_action.reason || null);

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
      setActivityNote(resumed.next_action.reason || null);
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
      setActivityNote(retried.next_action.reason || null);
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
    autoForget: boolean,
    includeImages: boolean
  ) {
    if (!task) return;
    const recordCount = task.records.length;

    const result = await api.fetchExportBytes(
      task.id,
      format,
      filename,
      autoForget,
      includeImages
    );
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
        `Saved ${result.filename} (${recordCount.toLocaleString()} rows) and cleared all session data.`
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

  async function handleForgetAndReset(keepPrompt = false) {
    if (task) {
      await chrome.runtime
        .sendMessage({
          type: "STOP_RESEARCH_LOOP",
          taskId: task.id,
        } satisfies ExtensionMessage)
        .catch(() => undefined);
      await api.clearTask(task.id).catch(() => undefined);
    }
    setTask(null);
    setActivityNote(null);
    if (!keepPrompt) {
      setObjective("");
    }
    setError(null);
  }

  if (booting) {
    return (
      <div className="min-h-screen linen-weave flex flex-col items-center justify-center gap-3">
        <DataloomLogo className="w-9 h-9" />
        <span className="font-serif-silk text-xs text-[#7A6052]">Loading Dataloom…</span>
      </div>
    );
  }

  const statusDotColor = userGeminiKey
    ? "#2E7D54"
    : !health
    ? "#B84237"
    : health.mock_mode
    ? "#C97954"
    : "#2E7D54";

  const statusTitle = userGeminiKey
    ? "Using your Gemini API key"
    : !health
    ? "Backend unreachable"
    : health.mock_mode
    ? "Dev Mock Mode"
    : "Gemini Live";

  return (
    <div className="min-h-screen linen-weave flex flex-col text-[#261C17]">
      {/* Unified Terracotta Silk Header */}
      <header className="px-4 pt-3.5 pb-3 flex items-center justify-between border-b border-[#A64B2A]/12">
        <div className="flex items-center gap-2.5 min-w-0">
          <DataloomLogo className="w-6 h-6 shrink-0 drop-shadow-sm" />
          <span className="font-serif-silk text-[17px] font-medium tracking-tight text-[#261C17]">
            Dataloom
          </span>
        </div>

        <div className="flex items-center gap-1.5 min-w-0">
          <button
            type="button"
            onClick={refreshActiveTab}
            title={`${activeTab ? activeTab.domain : "No webpage"} · ${statusTitle} (click to refresh)`}
            className="silk-pill inline-flex items-center gap-1.5 px-2.5 py-1 text-[11px] font-medium text-[#5C463A] hover:bg-white/90 max-w-[165px] transition"
          >
            <span
              className="w-1.5 h-1.5 rounded-full shrink-0"
              style={{ backgroundColor: statusDotColor }}
            />
            <span className="truncate">
              {activeTab ? activeTab.domain : "Open a site"}
            </span>
            <RefreshCw className="w-2.5 h-2.5 text-[#9A7E6E] shrink-0" />
          </button>

          <button
            type="button"
            onClick={() => setShowSettings((prev) => !prev)}
            title="Settings"
            className="p-1.5 rounded-xl text-[#7A6052] hover:text-[#261C17] hover:bg-white/60 transition"
          >
            {showSettings ? (
              <X className="w-4 h-4" />
            ) : (
              <Settings className="w-4 h-4" />
            )}
          </button>
        </div>
      </header>

      {/* Collapsible Settings Drawer */}
      {showSettings && (
        <form
          onSubmit={handleSaveSettings}
          className="mx-4 mt-3 silk-card p-3.5 space-y-3"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#261C17]">Settings</span>
            <span className="text-[11px] text-[#7A6052]">{statusTitle}</span>
          </div>

          <div className="space-y-1">
            <label className="flex items-center gap-1.5 text-[11px] font-medium text-[#6E5446]">
              <KeyRound className="w-3 h-3 text-[#A64B2A]" />
              Your Own Gemini API Key (optional)
            </label>
            <input
              type="password"
              value={userGeminiKey}
              onChange={(e) => setUserGeminiKey(e.target.value)}
              placeholder="Leave blank to use shared free quota"
              className="silk-input w-full px-3 py-1.5 text-xs font-mono-silk"
            />
            <p className="text-[11px] text-[#856B5C]">
              Only needed if shared quota is busy ·{" "}
              <a
                href="https://aistudio.google.com/apikey"
                target="_blank"
                rel="noreferrer"
                className="underline text-[#A64B2A]"
              >
                Get free key
              </a>
            </p>
          </div>

          <div className="pt-1 border-t border-[#A64B2A]/10">
            <button
              type="button"
              onClick={() => setShowAdvancedSettings((v) => !v)}
              className="w-full flex items-center justify-between text-[11px] text-[#856B5C] hover:text-[#261C17] transition"
            >
              <span>Advanced</span>
              {showAdvancedSettings ? (
                <ChevronUp className="w-3 h-3" />
              ) : (
                <ChevronDown className="w-3 h-3" />
              )}
            </button>

            {showAdvancedSettings && (
              <div className="mt-2 space-y-1">
                <div className="flex items-center justify-between">
                  <label className="text-[11px] font-medium text-[#6E5446]">
                    Backend URL
                  </label>
                  {apiUrl !== DEFAULT_API_BASE_URL && (
                    <button
                      type="button"
                      onClick={() => setApiUrl(DEFAULT_API_BASE_URL)}
                      className="text-[10px] underline text-[#A64B2A]"
                    >
                      Reset default
                    </button>
                  )}
                </div>
                <input
                  type="url"
                  required
                  value={apiUrl}
                  onChange={(e) => setApiUrl(e.target.value)}
                  placeholder={DEFAULT_API_BASE_URL}
                  className="silk-input w-full px-3 py-1.5 text-xs font-mono-silk"
                />
              </div>
            )}
          </div>

          <button
            type="submit"
            className="silk-btn w-full inline-flex items-center justify-center gap-1.5 text-xs font-semibold py-2"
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

      {/* Main Content */}
      <main className="flex-1 flex flex-col overflow-y-auto">
        {!task ? (
          <form
            onSubmit={handleCreatePlan}
            className="flex-1 px-4 py-5 flex flex-col justify-between gap-5"
          >
            <div className="space-y-4">
              {forgetNotice && (
                <div className="rounded-2xl bg-[#2E7D54]/10 border border-[#2E7D54]/25 px-3.5 py-2.5 text-xs text-[#1E5638]">
                  {forgetNotice}
                </div>
              )}

              <div className="space-y-1 pt-2">
                <h1 className="font-serif-silk text-[21px] leading-snug text-[#261C17]">
                  Gather scattered pages into one quiet sheet.
                </h1>
                <p className="text-xs text-[#7A6052]">
                  Describe what you want to collect from this website.
                </p>
              </div>

              <div className="silk-card p-3.5">
                <textarea
                  rows={5}
                  required
                  value={objective}
                  onChange={(e) => setObjective(e.target.value)}
                  onKeyDown={(e) => {
                    if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && objective.trim() && !busy) {
                      e.preventDefault();
                      e.currentTarget.form?.requestSubmit();
                    }
                  }}
                  placeholder="Describe what you want to find and which details to collect into Excel..."
                  className="w-full bg-transparent text-xs leading-relaxed text-[#261C17] placeholder:text-[#A08677] resize-none outline-none"
                />
              </div>

              {error && (
                <div className="rounded-2xl border border-[#B84237]/30 bg-[#B84237]/8 px-3.5 py-2.5 text-xs text-[#922C23]">
                  {error}
                </div>
              )}
            </div>

            <div className="space-y-2.5">
              <button
                type="submit"
                disabled={busy || !objective.trim()}
                className="silk-btn w-full inline-flex items-center justify-center gap-2 text-xs font-semibold py-3"
              >
                <Sparkles className="w-3.5 h-3.5" />
                {busy
                  ? wakingUp
                    ? "Waking up AI engine…"
                    : "Analyzing website…"
                  : "Analyze Website"}
              </button>

              {wakingUp ? (
                <p className="text-[11px] text-center text-[#7A6052]">
                  Free server is waking from sleep (~15–25s on first click).
                </p>
              ) : (
                <p className="text-[11px] text-center text-[#8C7263]">
                  Private · Forgotten right after download
                </p>
              )}
            </div>
          </form>
        ) : task.status === "awaiting_approval" ? (
          <PlanPreview
            task={task}
            busy={busy}
            onApproveAndStart={handleApproveAndStart}
            onBack={() => {
              void handleForgetAndReset(true);
            }}
          />
        ) : (
          <div className="flex-1 px-4 py-4 flex flex-col gap-3.5">
            {error && (
              <div className="rounded-2xl border border-[#B84237]/30 bg-[#B84237]/8 px-3.5 py-2.5 text-xs text-[#922C23]">
                {error}
              </div>
            )}

            <ProgressView
              task={task}
              activityNote={activityNote}
              busy={busy}
              onPause={handlePause}
              onResume={handleResume}
              onStop={handleStop}
              onRetryFailed={handleRetryFailed}
            />

            {task.status !== "running" && (
              <ResultsExportView
                task={task}
                onDownload={handleDownload}
                onUpdateCell={handleUpdateCell}
                onDeleteRecord={handleDeleteRecord}
              />
            )}

            {task.status !== "running" && (
              <button
                type="button"
                onClick={() => {
                  void handleForgetAndReset(false);
                }}
                className="silk-btn-secondary w-full inline-flex items-center justify-center gap-1.5 text-xs font-medium py-2.5"
              >
                <RotateCcw className="w-3.5 h-3.5" /> New Research Task
              </button>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
