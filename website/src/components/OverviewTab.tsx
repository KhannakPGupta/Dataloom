import {
  FileSpreadsheet,
  History,
  BookMarked,
  Database,
  Download,
  ExternalLink,
  Chrome,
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
      {/* Header */}
      <div className="border-b-2 border-[#1F2421] pb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-folio text-3xl font-bold text-[#1F2421]">Overview</h1>
          <p className="text-sm text-[#4A4E47] mt-1">
            Summary of your research runs, saved Excel workbooks, and templates.
          </p>
        </div>
      </div>

      {/* Symmetric 4-Column Metrics Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 border border-[#1F2421] bg-[#FAF6EC] divide-y lg:divide-y-0 lg:divide-x divide-[#C8BFA8]">
        <StatCell
          icon={<History className="w-4 h-4 text-[#B56E2B]" />}
          label="Research Tasks"
          value={history.length}
        />
        <StatCell
          icon={<Database className="w-4 h-4 text-[#264E36]" />}
          label="Records Collected"
          value={totalRecords}
        />
        <StatCell
          icon={<FileSpreadsheet className="w-4 h-4 text-[#264E36]" />}
          label="Saved Workbooks"
          value={workbooks.length}
        />
        <StatCell
          icon={<BookMarked className="w-4 h-4 text-[#B56E2B]" />}
          label="Templates"
          value={templates.length}
        />
      </div>

      {/* Symmetric Two-Column Equal-Height Cards */}
      <div className="grid lg:grid-cols-2 gap-6 items-stretch">
        <div className="folio-card p-5 flex flex-col justify-between gap-4">
          <div className="space-y-4">
            <div className="flex items-center justify-between border-b border-[#DDD5C3] pb-2.5">
              <h2 className="font-mono-atlas text-xs font-bold uppercase tracking-wider text-[#1F2421]">
                Saved Excel Workbooks
              </h2>
              <span className="font-mono-atlas text-[11px] text-[#264E36]">
                CONTINUE-LATER READY
              </span>
            </div>

            {workbooks.length === 0 ? (
              <p className="text-sm text-[#6E685C] py-8 text-center">
                No saved workbooks yet. Run a task in the Chrome Side Panel and check{" "}
                <strong>“Also save Excel workbook to my account”</strong>.
              </p>
            ) : (
              <div className="divide-y divide-[#E7DFCE]">
                {workbooks.slice(0, 5).map((wb) => (
                  <div
                    key={wb.id}
                    className="py-3 flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <button
                        type="button"
                        onClick={() => onOpenWorkbook(wb.id)}
                        className="font-folio text-base font-bold text-[#1F2421] hover:text-[#264E36] truncate block text-left"
                      >
                        {wb.name}
                      </button>
                      <div className="font-mono-atlas text-[11px] text-[#6E685C] truncate">
                        {wb.filename} · {wb.record_count} rows · {wb.domains.join(", ")}
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0 font-mono-atlas text-[11px]">
                      <button
                        type="button"
                        onClick={() => onOpenWorkbook(wb.id)}
                        className="atlas-outline-btn inline-flex items-center gap-1 px-2.5 py-1.5"
                      >
                        <ExternalLink className="w-3 h-3" /> Open
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          void webApi.downloadWorkbook(wb.id, "xlsx", wb.filename)
                        }
                        className="atlas-btn inline-flex items-center gap-1 px-2.5 py-1.5 font-semibold"
                      >
                        <Download className="w-3 h-3" /> .XLSX
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="folio-card p-5 flex flex-col justify-between gap-4">
          <div className="space-y-4">
            <div className="flex items-center justify-between border-b border-[#DDD5C3] pb-2.5">
              <h2 className="font-mono-atlas text-xs font-bold uppercase tracking-wider text-[#1F2421]">
                Recent Research Tasks
              </h2>
              <span className="font-mono-atlas text-[11px] text-[#6E685C]">
                LATEST RUNS
              </span>
            </div>

            {history.length === 0 ? (
              <p className="text-sm text-[#6E685C] py-8 text-center">
                Your research history will appear here automatically after your first run.
              </p>
            ) : (
              <div className="divide-y divide-[#E7DFCE]">
                {history.slice(0, 5).map((item) => (
                  <div key={item.id} className="py-3 space-y-1">
                    <div className="flex items-center justify-between gap-2 font-mono-atlas text-[11px]">
                      <span className="font-semibold text-[#264E36]">{item.domain}</span>
                      <span className="uppercase px-2 py-0.5 bg-[#EFE8D8] border border-[#D4CBB7] text-[#4A4E47]">
                        {item.status}
                      </span>
                    </div>
                    <p className="text-sm text-[#1F2421] line-clamp-1">
                      {item.objective}
                    </p>
                    <div className="font-mono-atlas text-[11px] text-[#6E685C]">
                      {item.records_extracted} records · {item.pages_visited} pages visited
                      {item.export_filename ? ` · ${item.export_filename}` : ""}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Side Panel Tip */}
      <div className="folio-inset p-4 flex items-start gap-3 text-xs text-[#4A4E47]">
        <Chrome className="w-4 h-4 text-[#264E36] shrink-0 mt-0.5" />
        <p className="leading-relaxed">
          <span className="font-mono-atlas font-bold text-[#1F2421] uppercase">
            Continue Across Websites:
          </span>{" "}
          Any Excel workbook saved here appears automatically in the{" "}
          <strong>“Continue in Saved Excel Workbook”</strong> dropdown inside the Chrome
          Side Panel so you can append and deduplicate new records from other sites.
        </p>
      </div>
    </div>
  );
}

function StatCell({
  icon,
  label,
  value,
}: {
  icon: React.ReactNode;
  label: string;
  value: number;
}) {
  return (
    <div className="p-4 space-y-1">
      <div className="flex items-center gap-2 font-mono-atlas text-[11px] uppercase tracking-wider text-[#6E685C]">
        {icon}
        <span>{label}</span>
      </div>
      <div className="font-folio text-3xl font-bold text-[#1F2421]">{value}</div>
    </div>
  );
}
