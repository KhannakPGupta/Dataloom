import { useEffect, useState } from "react";
import {
  LayoutDashboard,
  FileSpreadsheet,
  History,
  BookMarked,
  Settings,
  LogOut,
  RefreshCw,
} from "lucide-react";
import { clearStoredToken, getStoredToken, webApi } from "./lib/api";
import type {
  HealthResponse,
  ResearchHistoryEntry,
  SavedWorkbookMeta,
  TemplateRecord,
  UserProfile,
} from "./lib/types";
import { LandingAuth } from "./components/LandingAuth";
import { OverviewTab } from "./components/OverviewTab";
import { WorkbooksTab } from "./components/WorkbooksTab";
import { HistoryTab } from "./components/HistoryTab";
import { TemplatesTab } from "./components/TemplatesTab";
import { SettingsTab } from "./components/SettingsTab";

type TabId = "overview" | "workbooks" | "history" | "templates" | "settings";

export function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [booting, setBooting] = useState(true);

  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [selectedWorkbookId, setSelectedWorkbookId] = useState<string | null>(null);

  const [workbooks, setWorkbooks] = useState<SavedWorkbookMeta[]>([]);
  const [history, setHistory] = useState<ResearchHistoryEntry[]>([]);
  const [templates, setTemplates] = useState<TemplateRecord[]>([]);
  const [refreshing, setRefreshing] = useState(false);

  async function refreshWorkspaceData() {
    setRefreshing(true);
    try {
      const [h, wbs, hist, tpls] = await Promise.all([
        webApi.health().catch(() => null),
        webApi.listWorkbooks().catch(() => []),
        webApi.listHistory().catch(() => []),
        webApi.listTemplates().catch(() => []),
      ]);
      setHealth(h);
      setWorkbooks(wbs);
      setHistory(hist);
      setTemplates(tpls);
    } finally {
      setRefreshing(false);
    }
  }

  useEffect(() => {
    (async () => {
      try {
        const h = await webApi.health().catch(() => null);
        setHealth(h);
        if (getStoredToken()) {
          try {
            const me = await webApi.me();
            setUser(me.profile);
            await refreshWorkspaceData();
          } catch {
            clearStoredToken();
          }
        }
      } finally {
        setBooting(false);
      }
    })();
  }, []);

  function handleLogout() {
    clearStoredToken();
    setUser(null);
    setWorkbooks([]);
    setHistory([]);
    setTemplates([]);
    setSelectedWorkbookId(null);
  }

  if (booting) {
    return (
      <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">
        Loading Dataloom...
      </div>
    );
  }

  if (!user) {
    return (
      <LandingAuth
        health={health}
        onAuthenticated={(profile) => {
          setUser(profile);
          void refreshWorkspaceData();
        }}
      />
    );
  }

  const navItems: { id: TabId; label: string; icon: React.ReactNode; badge?: number }[] = [
    { id: "overview", label: "Overview", icon: <LayoutDashboard className="w-4 h-4" /> },
    {
      id: "workbooks",
      label: "My Workbooks",
      icon: <FileSpreadsheet className="w-4 h-4" />,
      badge: workbooks.length,
    },
    {
      id: "history",
      label: "Research History",
      icon: <History className="w-4 h-4" />,
      badge: history.length,
    },
    {
      id: "templates",
      label: "Templates",
      icon: <BookMarked className="w-4 h-4" />,
      badge: templates.length,
    },
    { id: "settings", label: "Settings", icon: <Settings className="w-4 h-4" /> },
  ];

  return (
    <div className="min-h-screen bg-slate-50 flex">
      {/* Sidebar */}
      <aside className="w-64 bg-slate-900 text-slate-200 flex flex-col justify-between p-4 shrink-0">
        <div className="space-y-6">
          <div className="flex items-center gap-2.5 px-2 pt-1">
            <div className="w-8 h-8 rounded-lg bg-indigo-500 flex items-center justify-center font-bold text-white">
              D
            </div>
            <div>
              <div className="font-bold text-sm text-white leading-none">Dataloom</div>
              <div className="text-[11px] text-slate-400 mt-0.5">
                {health?.mock_mode ? "Dev Mock Mode" : "Gemini AI Ready"}
              </div>
            </div>
          </div>

          <nav className="space-y-1">
            {navItems.map((item) => {
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    setActiveTab(item.id);
                    if (item.id !== "workbooks") setSelectedWorkbookId(null);
                  }}
                  className={`w-full flex items-center justify-between px-3 py-2.5 rounded-xl text-sm font-medium transition ${
                    active
                      ? "bg-indigo-600 text-white shadow-xs"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`}
                >
                  <span className="flex items-center gap-2.5">
                    {item.icon}
                    {item.label}
                  </span>
                  {item.badge !== undefined && item.badge > 0 && (
                    <span
                      className={`text-[11px] px-2 py-0.5 rounded-full font-semibold ${
                        active
                          ? "bg-white/20 text-white"
                          : "bg-slate-800 text-slate-300"
                      }`}
                    >
                      {item.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>
        </div>

        {/* Account Footer */}
        <div className="pt-4 border-t border-slate-800 space-y-2">
          <div className="px-2">
            <div className="text-xs font-semibold text-white truncate">
              {user.display_name}
            </div>
            <div className="text-[11px] text-slate-400 truncate">{user.email}</div>
          </div>
          <div className="flex gap-1.5">
            <button
              type="button"
              onClick={() => void refreshWorkspaceData()}
              className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 py-2 text-xs font-medium text-slate-200"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? "animate-spin" : ""}`} />
              Sync
            </button>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-slate-800 hover:bg-rose-600 px-3 py-2 text-xs font-medium text-slate-200 hover:text-white transition"
            >
              <LogOut className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Workspace */}
      <main className="flex-1 p-6 lg:p-8 overflow-y-auto">
        <div className="max-w-6xl mx-auto">
          {activeTab === "overview" && (
            <OverviewTab
              workbooks={workbooks}
              history={history}
              templates={templates}
              onOpenWorkbook={(id) => {
                setSelectedWorkbookId(id);
                setActiveTab("workbooks");
              }}
            />
          )}

          {activeTab === "workbooks" && (
            <WorkbooksTab
              workbooks={workbooks}
              selectedId={selectedWorkbookId}
              onSelect={setSelectedWorkbookId}
              onRefresh={refreshWorkspaceData}
            />
          )}

          {activeTab === "history" && (
            <HistoryTab history={history} onRefresh={refreshWorkspaceData} />
          )}

          {activeTab === "templates" && (
            <TemplatesTab templates={templates} onRefresh={refreshWorkspaceData} />
          )}

          {activeTab === "settings" && (
            <SettingsTab
              user={user}
              health={health}
              onUserUpdated={setUser}
              onAccountDeleted={handleLogout}
            />
          )}
        </div>
      </main>
    </div>
  );
}
