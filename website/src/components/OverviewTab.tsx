import {
  FileSpreadsheet,
  History,
  BookMarked,
  Database,
  Download,
  ExternalLink,
} from "lucide-react";
import type {
  ResearchHistoryEntry,
  SavedWorkbookMeta,
  TemplateRecord,
} from "../lib/types";
import { webApi } from "../lib/api";

interface OverviewTabProps {
  workbooks: SavedWorkbookMeta[];
  history: ResearchHistoryEntry[];
  templates: TemplateRecord[];
  onOpenWorkbook: (id: string) => void;
}

export function OverviewTab({
  workbooks,
  history,
  templates,
  onOpenWorkbook,
}: OverviewTabProps) {
  const totalRecords = history.reduce((sum, h) => sum + (h.records_extracted || 0), 0);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Workspace Overview</h1>
        <p className="text-sm text-slate-500 mt-1">
          Manage your saved Excel workbooks, research history, and reusable templates.
        </p>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          icon={<History className="w-5 h-5 text-indigo-600" />}
          label="Research Tasks"
          value={history.length}
        />
        <StatCard
          icon={<Database className="w-5 h-5 text-emerald-600" />}
          label="Records Collected"
          value={totalRecords}
        />
        <StatCard
          icon={<FileSpreadsheet className="w-5 h-5 text-sky-600" />}
          label="Saved Excel Workbooks"
          value={workbooks.length}
        />
        <StatCard
          icon={<BookMarked className="w-5 h-5 text-amber-600" />}
          label="Saved Templates"
          value={templates.length}
        />
      </div>

      {/* Two-Column Recent Activity */}
      <div className="grid lg:grid-cols-2 gap-6">
        {/* Recently Saved Workbooks */}
        <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900 uppercase tracking-wide">
              Saved Excel Workbooks
            </h2>
            <span className="text-xs text-slate-500">Continue anytime in Chrome</span>
          </div>

          {workbooks.length === 0 ? (
            <p className="text-sm text-slate-500 py-6 text-center">
              No saved workbooks yet. Run a research task in the Chrome Side Panel and
              check <strong>"Save Excel workbook to my account"</strong>.
            </p>
          ) : (
            <div className="divide-y divide-slate-100">
              {workbooks.slice(0, 5).map((wb) => (
                <div
                  key={wb.id}
                  className="py-3 flex items-center justify-between gap-3"
                >
                  <div className="min-w-0">
                    <button
                      type="button"
                      onClick={() => onOpenWorkbook(wb.id)}
                      className="text-sm font-semibold text-slate-900 hover:text-indigo-600 truncate block text-left"
                    >
                      {wb.name}
                    </button>
                    <div className="text-xs text-slate-500 truncate">
                      {wb.filename} • {wb.record_count} rows • {wb.domains.join(", ")}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => onOpenWorkbook(wb.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 hover:bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700"
                    >
                      <ExternalLink className="w-3.5 h-3.5" /> View
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        void webApi.downloadWorkbook(wb.id, "xlsx", wb.filename)
                      }
                      className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 px-2.5 py-1.5 text-xs font-semibold text-white"
                    >
                      <Download className="w-3.5 h-3.5" /> .xlsx
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Recent Research Tasks */}
        <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-4">
          <h2 className="text-sm font-bold text-slate-900 uppercase tracking-wide">
            Recent Research Tasks
          </h2>

          {history.length === 0 ? (
            <p className="text-sm text-slate-500 py-6 text-center">
              Your research history will appear here automatically after your first run.
            </p>
          ) : (
            <div className="divide-y divide-slate-100">
              {history.slice(0, 5).map((item) => (
                <div key={item.id} className="py-3 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-indigo-700">
                      {item.domain}
                    </span>
                    <span className="text-[11px] font-semibold uppercase px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">
                      {item.status}
                    </span>
                  </div>
                  <p className="text-sm text-slate-800 line-clamp-1">{item.objective}</p>
                  <div className="text-xs text-slate-500">
                    {item.records_extracted} records • {item.pages_visited} pages visited
                    {item.export_filename ? ` • ${item.export_filename}` : ""}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function StatCard({
  icon,
  label,
  value,
}: {
  icon: React.ReactNode;
  label: string;
  value: number;
}) {
  return (
    <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs flex items-center gap-4">
      <div className="w-11 h-11 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-center shrink-0">
        {icon}
      </div>
      <div>
        <div className="text-2xl font-bold text-slate-900 leading-tight">{value}</div>
        <div className="text-xs font-medium text-slate-500">{label}</div>
      </div>
    </div>
  );
}
