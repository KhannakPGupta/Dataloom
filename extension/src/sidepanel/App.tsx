import { useEffect, useState } from "react";
import {
  Globe,
  LogOut,
  RefreshCw,
  Compass,
  BookOpen,
  PlusCircle,
} from "lucide-react";
import {
  api,
  clearAuthSession,
  DEFAULT_API_BASE_URL,
  getStoredSession,
} from "../shared/api";
import type {
  ActiveTabInfo,
  DatasetSchema,
  ExportFormat,
  ExtensionMessage,
  HealthResponse,
  PageSnapshot,
  SavedWorkbookMeta,
  TaskLimits,
  TaskSessionState,
  UserProfile,
} from "../shared/types";
import { AuthView } from "./components/AuthView";
import { PlanPreview } from "./components/PlanPreview";
import { ProgressView } from "./components/ProgressView";
import { ResultsExportView } from "./components/ResultsExportView";

const EXAMPLE_PROMPTS = [
  "Find all agricultural hoses on this website and collect their product names, product codes, diameters, materials, pressure ratings, lengths, and prices.",
  "Find all recipes containing paneer on this website. Collect recipe names, ingredients, quantities, cooking time, servings, and instructions.",
  "Find all upcoming events on this website and collect their titles, dates, venues, and registration links.",
];

export function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [apiUrl, setApiUrl] = useState(DEFAULT_API_BASE_URL);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [activeTab, setActiveTab] = useState<ActiveTabInfo | null>(null);
  const [workbooks, setWorkbooks] = useState<SavedWorkbookMeta[]>([]);

  const [objective, setObjective] = useState("");
  const [continueWorkbookId, setContinueWorkbookId] = useState<string>("");
  const [maxPages, setMaxPages] = useState(25);
  const [task, setTask] = useState<TaskSessionState | null>(null);

  const [busy, setBusy] = useState(false);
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

  async function loadUserWorkspace() {
    try {
      const [h, wbs] = await Promise.all([
        api.health().catch(() => null),
        api.listWorkbooks().catch(() => []),
      ]);
      setHealth(h);
      setWorkbooks(wbs);
    } catch {
      // handled per action
    }
  }

  useEffect(() => {
    (async () => {
      try {
        const stored = await getStoredSession();
        setApiUrl(stored.apiBaseUrl);
        await refreshActiveTab();
        const h = await api.health().catch(() => null);
        setHealth(h);

        if (stored.accessToken) {
          try {
            const me = await api.me();
            setUser(me.profile);
            const wbs = await api.listWorkbooks().catch(() => []);
            setWorkbooks(wbs);
          } catch {
            await clearAuthSession();
          }
        }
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

  async function handleLogout() {
    if (task) {
      await chrome.runtime.sendMessage({
        type: "STOP_RESEARCH_LOOP",
        taskId: task.id,
      } satisfies ExtensionMessage);
    }
    await clearAuthSession();
    setUser(null);
    setTask(null);
  }

  async function handleCreatePlan(e: React.FormEvent) {
    e.preventDefault();
    if (!objective.trim()) return;
    setBusy(true);
    setError(null);

    try {
      // Refresh active tab and request host access ONLY for this specific website's origin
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

      const planned = await api.planResearch(
        objective.trim(),
        capRes.snapshot,
        { max_pages: maxPages, max_duration_seconds: 300, polite_delay_ms: 1200 },
        continueWorkbookId || null
      );
      setTask(planned);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create research plan.");
    } finally {
      setBusy(false);
    }
  }

  async function handleApproveAndStart(schema: DatasetSchema, limits: TaskLimits) {
    if (!task) return;
    setBusy(true);
    setError(null);
    try {
      await api.updateConfig(task.id, schema, limits);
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
    try {
      await chrome.runtime.sendMessage({
        type: "PAUSE_RESEARCH_LOOP",
        taskId: task.id,
      } satisfies ExtensionMessage);
      const updated = await api.pauseTask(task.id);
      setTask(updated);
    } finally {
      setBusy(false);
    }
  }

  async function handleResume() {
    if (!task) return;
    setBusy(true);
    try {
      const resumed = await api.resumeTask(task.id);
      setTask(resumed.task);
      await chrome.runtime.sendMessage({
        type: "RESUME_RESEARCH_LOOP",
        taskId: task.id,
        nextAction: resumed.next_action,
      } satisfies ExtensionMessage);
    } finally {
      setBusy(false);
    }
  }

  async function handleStop() {
    if (!task) return;
    setBusy(true);
    try {
      await chrome.runtime.sendMessage({
        type: "STOP_RESEARCH_LOOP",
        taskId: task.id,
      } satisfies ExtensionMessage);
      const stopped = await api.stopTask(task.id);
      setTask(stopped);
    } finally {
      setBusy(false);
    }
  }

  async function handleRetryFailed() {
    if (!task) return;
    setBusy(true);
    try {
      const retried = await api.retryFailed(task.id);
      setTask(retried.task);
      await chrome.runtime.sendMessage({
        type: "RESUME_RESEARCH_LOOP",
        taskId: task.id,
        nextAction: retried.next_action,
      } satisfies ExtensionMessage);
    } finally {
      setBusy(false);
    }
  }

  async function handleDownload(
    format: ExportFormat,
    filename: string,
    saveToAccount: boolean
  ) {
    if (!task) return;
    const res = (await chrome.runtime.sendMessage({
      type: "DOWNLOAD_EXPORT",
      taskId: task.id,
      format,
      filename,
      saveToAccount,
    } satisfies ExtensionMessage)) as { ok: boolean; error?: string };

    if (!res?.ok) {
      throw new Error(res?.error || "Download failed.");
    }
    if (saveToAccount) {
      const wbs = await api.listWorkbooks().catch(() => workbooks);
      setWorkbooks(wbs);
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

  if (booting) {
    return (
      <div className="min-h-screen flex items-center justify-center font-folio italic text-xs text-[#6E685C]">
        Loading Dataloom...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F6F1E6] flex flex-col">
      {/* Unified Parchment & Ink Header */}
      <header className="bg-[#FFFDF8] border-b-2 border-[#1F2421] px-3.5 py-2.5 flex items-center justify-between">
        <div>
          <div className="font-folio text-lg font-bold text-[#1F2421] leading-none">
            Dataloom
          </div>
          <div className="font-mono-atlas text-[10px] text-[#6E685C] mt-0.5">
            Autonomous Research Agent
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          {health && (
            <span
              className={`font-mono-atlas text-[10px] font-semibold px-2 py-0.5 border ${
                health.mock_mode
                  ? "bg-[#B56E2B]/12 text-[#8E521C] border-[#B56E2B]/35"
                  : "bg-[#264E36]/12 text-[#264E36] border-[#264E36]/35"
              }`}
            >
              {health.mock_mode ? "MOCK MODE" : "GEMINI LIVE"}
            </span>
          )}
          {user && (
            <button
              type="button"
              onClick={handleLogout}
              title={`Sign out (${user.email})`}
              className="p-1 text-[#6E685C] hover:text-[#9E3329]"
            >
              <LogOut className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </header>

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

      {/* Main Content */}
      <main className="flex-1 overflow-y-auto">
        {!user ? (
          <AuthView
            initialApiUrl={apiUrl}
            onAuthenticated={(profile) => {
              setUser(profile);
              void loadUserWorkspace();
            }}
          />
        ) : !task ? (
          <form onSubmit={handleCreatePlan} className="p-3 space-y-3">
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

            {workbooks.length > 0 && (
              <div className="ext-card p-3 space-y-1.5">
                <label className="flex items-center gap-1.5 font-mono-atlas text-[11px] font-bold uppercase text-[#1F2421]">
                  <BookOpen className="w-3.5 h-3.5 text-[#264E36]" />
                  Continue in Saved Workbook
                </label>
                <select
                  value={continueWorkbookId}
                  onChange={(e) => setContinueWorkbookId(e.target.value)}
                  className="ext-input w-full px-2.5 py-1.5 text-xs font-mono-atlas"
                >
                  <option value="">Start a new Excel workbook</option>
                  {workbooks.map((wb) => (
                    <option key={wb.id} value={wb.id}>
                      {wb.filename} ({wb.record_count} rows)
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="ext-card p-3 flex items-center justify-between">
              <div>
                <div className="font-mono-atlas text-[11px] font-bold uppercase text-[#1F2421]">
                  Page Limit
                </div>
                <div className="text-[11px] text-[#6E685C]">
                  Stops safely after this many pages
                </div>
              </div>
              <input
                type="number"
                min={1}
                max={100}
                value={maxPages}
                onChange={(e) => setMaxPages(Number(e.target.value) || 25)}
                className="ext-input w-20 px-2 py-1 text-xs font-mono-atlas text-right"
              />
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
              {busy ? "Analyzing Website..." : "Analyze Website & Create Plan"}
            </button>
          </form>
        ) : task.status === "awaiting_approval" ? (
          <PlanPreview
            task={task}
            busy={busy}
            onApproveAndStart={handleApproveAndStart}
            onBack={() => setTask(null)}
          />
        ) : (
          <div className="p-3 space-y-3">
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
                  setTask(null);
                  setError(null);
                  void loadUserWorkspace();
                }}
                className="w-full inline-flex items-center justify-center gap-1.5 border border-[#1F2421] bg-[#FFFDF8] hover:bg-[#EFE8D8] text-[#1F2421] font-mono-atlas text-xs font-semibold uppercase py-2"
              >
                <PlusCircle className="w-3.5 h-3.5" /> Start New Research Task
              </button>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
