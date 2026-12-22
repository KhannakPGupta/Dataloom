import { useEffect, useState } from "react";
import {
  Compass,
  FileSpreadsheet,
  ScrollText,
  BookMarked,
  SlidersHorizontal,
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
      <div className="min-h-screen flex items-center justify-center font-folio italic text-base text-[#4A4E47]">
        Opening Dataloom Folio...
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

  const navItems: {
    id: TabId;
    numeral: string;
    label: string;
    icon: React.ReactNode;
    badge?: number;
  }[] = [
    { id: "overview", numeral: "I.", label: "Overview", icon: <Compass className="w-4 h-4" /> },
    {
      id: "workbooks",
      numeral: "II.",
      label: "My Folios",
      icon: <FileSpreadsheet className="w-4 h-4" />,
      badge: workbooks.length,
    },
    {
      id: "history",
      numeral: "III.",
      label: "Expedition Log",
      icon: <ScrollText className="w-4 h-4" />,
      badge: history.length,
    },
    {
      id: "templates",
      numeral: "IV.",
      label: "Field Briefs",
      icon: <BookMarked className="w-4 h-4" />,
      badge: templates.length,
    },
    {
      id: "settings",
      numeral: "V.",
      label: "Settings",
      icon: <SlidersHorizontal className="w-4 h-4" />,
    },
  ];

  return (
    <div className="min-h-screen p-3 sm:p-5 lg:p-6">
      <div className="max-w-7xl mx-auto folio-frame min-h-[calc(100vh-3rem)] flex flex-col lg:flex-row overflow-hidden">
        {/* Left Archival Index Sidebar */}
        <aside className="lg:w-64 bg-[#FAF6EC] border-b lg:border-b-0 lg:border-r border-[#C8BFA8] p-5 flex flex-col justify-between gap-6 shrink-0">
          <div className="space-y-6">
            {/* Masthead Emblem */}
            <div className="border-b-2 border-[#1F2421] pb-4 space-y-1">
              <div className="font-mono-atlas text-[10px] uppercase tracking-[0.2em] text-[#B56E2B]">
                Cartographer's Desk
              </div>
              <div className="font-folio text-2xl font-bold tracking-tight text-[#1F2421] leading-none">
                Dataloom
              </div>
              <div className="font-mono-atlas text-[11px] text-[#264E36] pt-1">
                ● {health?.mock_mode ? "DEV MOCK MODE" : "GEMINI LIVE"}
              </div>
            </div>

            {/* Roman Numeral Chapter Nav */}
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
                    className={`w-full flex items-center justify-between px-3 py-2.5 text-sm transition border ${
                      active
                        ? "bg-[#264E36] text-[#FFFDF8] border-[#1D3C29] font-semibold"
                        : "bg-transparent border-transparent text-[#3B3F39] hover:bg-[#EFE8D8] hover:border-[#D4CBB7]"
                    }`}
                  >
                    <span className="flex items-center gap-2.5">
                      <span
                        className={`font-folio italic text-xs w-5 text-left ${
                          active ? "text-[#E6D5B8]" : "text-[#B56E2B]"
                        }`}
                      >
                        {item.numeral}
                      </span>
                      {item.icon}
                      <span>{item.label}</span>
                    </span>
                    {item.badge !== undefined && item.badge > 0 && (
                      <span
                        className={`font-mono-atlas text-[11px] px-1.5 py-0.5 ${
                          active
                            ? "bg-[#FFFDF8]/20 text-[#FFFDF8]"
                            : "bg-[#EFE8D8] text-[#4A4E47] border border-[#D4CBB7]"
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
          <div className="pt-4 border-t border-[#C8BFA8] space-y-3">
            <div>
              <div className="font-folio text-sm font-bold text-[#1F2421] truncate">
                {user.display_name}
              </div>
              <div className="font-mono-atlas text-[11px] text-[#6E685C] truncate">
                {user.email}
              </div>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void refreshWorkspaceData()}
                className="atlas-outline-btn flex-1 inline-flex items-center justify-center gap-1.5 py-1.5 font-mono-atlas text-[11px] font-semibold uppercase"
              >
                <RefreshCw
                  className={`w-3.5 h-3.5 ${refreshing ? "animate-spin" : ""}`}
                />
                Sync
              </button>
              <button
                type="button"
                onClick={handleLogout}
                title="Sign out"
                className="border border-[#C8BFA8] bg-[#FFFDF8] hover:bg-[#9E3329] hover:text-[#FFFDF8] hover:border-[#9E3329] px-3 py-1.5 text-[#4A4E47] transition"
              >
                <LogOut className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </aside>

        {/* Main Folio Page */}
        <main className="flex-1 p-6 sm:p-8 lg:p-10 bg-[#FFFDF8] overflow-y-auto">
          <div className="max-w-5xl mx-auto">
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
    </div>
  );
}
