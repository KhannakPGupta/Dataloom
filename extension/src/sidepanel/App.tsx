import { useEffect, useState } from "react";
import {
  Globe,
  LogOut,
  RefreshCw,
  Sparkles,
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
    chrome.runtime.onMessage.addListener(onMessage);
    return () => chrome.runtime.onMessage.removeListener(onMessage);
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
      <div className="min-h-screen flex items-center justify-center text-xs text-slate-500">
        Loading Dataloom...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      {/* Top Bar */}
      <header className="bg-slate-900 text-white px-3.5 py-2.5 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="w-6 h-6 rounded-md bg-indigo-500 flex items-center justify-center font-bold text-xs">
            D
          </div>
          <div>
            <div className="text-xs font-bold leading-none">Dataloom</div>
            <div className="text-[10px] text-slate-300 mt-0.5">
              Autonomous Research Agent
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          {health && (
            <span
              className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                health.mock_mode
                  ? "bg-amber-400/20 text-amber-200 border border-amber-400/30"
                  : "bg-emerald-400/20 text-emerald-200 border border-emerald-400/30"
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
              className="p-1 text-slate-300 hover:text-white"
            >
              <LogOut className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </header>

      {/* Active Website Strip */}
      <div className="bg-white border-b border-slate-200 px-3.5 py-1.5 flex items-center justify-between text-[11px]">
        <div className="flex items-center gap-1.5 min-w-0 text-slate-700">
          <Globe className="w-3.5 h-3.5 text-indigo-600 shrink-0" />
          <span className="truncate font-medium">
            {activeTab ? activeTab.domain : "Open a website tab to research"}
          </span>
        </div>
        <button
          type="button"
          onClick={refreshActiveTab}
          title="Refresh active tab"
          className="text-slate-400 hover:text-slate-700"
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
            <div className="rounded-xl bg-white border border-slate-200 p-3 shadow-xs space-y-2.5">
              <label className="block text-xs font-bold text-slate-900">
                What do you want Dataloom to find on this website?
              </label>
              <textarea
                rows={4}
                required
                value={objective}
                onChange={(e) => setObjective(e.target.value)}
                placeholder="Example: Find all agricultural hoses on this website and collect their names, product codes, diameters, materials, pressure ratings, lengths, and prices."
                className="w-full rounded-lg border border-slate-300 p-2.5 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />

              {/* Quick Examples */}
              <div className="space-y-1">
                <div className="text-[10px] font-semibold text-slate-500 uppercase">
                  Try an example prompt
                </div>
                <div className="flex flex-wrap gap-1">
                  {["Agricultural Hoses", "Paneer Recipes", "Upcoming Events"].map(
                    (label, idx) => (
                      <button
                        key={label}
                        type="button"
                        onClick={() => setObjective(EXAMPLE_PROMPTS[idx])}
                        className="text-[11px] bg-slate-100 hover:bg-indigo-50 hover:text-indigo-700 text-slate-700 px-2 py-1 rounded-md transition"
                      >
                        {label}
                      </button>
                    )
                  )}
                </div>
              </div>
            </div>

            {/* Continue in Saved Excel Workbook */}
            {workbooks.length > 0 && (
              <div className="rounded-xl bg-white border border-slate-200 p-3 shadow-xs space-y-1.5">
                <label className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                  <BookOpen className="w-3.5 h-3.5 text-indigo-600" />
                  Continue in Saved Excel Workbook (Optional)
                </label>
                <select
                  value={continueWorkbookId}
                  onChange={(e) => setContinueWorkbookId(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
                >
                  <option value="">Start a brand-new Excel workbook</option>
                  {workbooks.map((wb) => (
                    <option key={wb.id} value={wb.id}>
                      {wb.filename} ({wb.record_count} rows)
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="rounded-xl bg-white border border-slate-200 p-3 shadow-xs flex items-center justify-between">
              <div>
                <div className="text-xs font-semibold text-slate-800">Page Limit</div>
                <div className="text-[11px] text-slate-500">
                  Stops safely after this many pages
                </div>
              </div>
              <input
                type="number"
                min={1}
                max={100}
                value={maxPages}
                onChange={(e) => setMaxPages(Number(e.target.value) || 25)}
                className="w-20 rounded-lg border border-slate-300 px-2 py-1 text-xs text-right"
              />
            </div>

            {error && (
              <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={busy || !objective.trim()}
              className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-semibold py-2.5 shadow-xs transition"
            >
              <Sparkles className="w-4 h-4" />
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
                className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold py-2"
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
