import {
  FileSpreadsheet,
  ScrollText,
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
    <div className="space-y-8">
      {/* Chapter Header */}
      <div className="border-b-2 border-[#1F2421] pb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="font-mono-atlas text-xs uppercase tracking-[0.18em] text-[#B56E2B]">
            Chapter I · Atlas Summary
          </div>
          <h1 className="font-folio text-3xl font-bold text-[#1F2421] mt-1">
            Workspace Overview
          </h1>
        </div>
        <p className="font-folio italic text-sm text-[#4A4E47]">
          All saved Excel folios, expedition summaries, and reusable field briefs.
        </p>
      </div>

      {/* Engraved 4-Column Index Metrics */}
      <div className="grid grid-cols-2 lg:grid-cols-4 border border-[#1F2421] bg-[#FAF6EC] divide-y lg:divide-y-0 lg:divide-x divide-[#C8BFA8]">
        <StatCell
          icon={<ScrollText className="w-4 h-4 text-[#B56E2B]" />}
          label="Expeditions"
          value={history.length}
        />
        <StatCell
          icon={<Database className="w-4 h-4 text-[#264E36]" />}
          label="Specimens Pressed"
          value={totalRecords}
        />
        <StatCell
          icon={<FileSpreadsheet className="w-4 h-4 text-[#264E36]" />}
          label="Saved Folios (.xlsx)"
          value={workbooks.length}
        />
        <StatCell
          icon={<BookMarked className="w-4 h-4 text-[#B56E2B]" />}
          label="Field Briefs"
          value={templates.length}
        />
      </div>

      {/* Two-Column Broadsheet Spread */}
      <div className="grid lg:grid-cols-2 gap-6">
        {/* Saved Excel Folios */}
        <div className="folio-card p-5 space-y-4">
          <div className="flex items-center justify-between border-b border-[#DDD5C3] pb-2.5">
            <h2 className="font-mono-atlas text-xs font-bold uppercase tracking-wider text-[#1F2421]">
              Saved Excel Folios
            </h2>
            <span className="font-mono-atlas text-[11px] text-[#264E36]">
              CONTINUE-LATER READY
            </span>
          </div>

          {workbooks.length === 0 ? (
            <p className="font-folio italic text-sm text-[#6E685C] py-6 text-center">
              No saved folios yet. Run a research expedition in the Chrome Side Panel and
              tick <strong>“Also save Excel workbook to my account”</strong>.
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

        {/* Recent Expeditions */}
        <div className="folio-card p-5 space-y-4">
          <div className="flex items-center justify-between border-b border-[#DDD5C3] pb-2.5">
            <h2 className="font-mono-atlas text-xs font-bold uppercase tracking-wider text-[#1F2421]">
              Recent Expeditions
            </h2>
            <span className="font-mono-atlas text-[11px] text-[#6E685C]">
              LIGHTWEIGHT LOG
            </span>
          </div>

          {history.length === 0 ? (
            <p className="font-folio italic text-sm text-[#6E685C] py-6 text-center">
              Your expedition history will be recorded here automatically once you start
              researching websites.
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
                  <p className="text-sm text-[#1F2421] line-clamp-1">{item.objective}</p>
                  <div className="font-mono-atlas text-[11px] text-[#6E685C]">
                    {item.records_extracted} records · {item.pages_visited} pages charted
                    {item.export_filename ? ` · ${item.export_filename}` : ""}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Side Panel Companion Reminder */}
      <div className="folio-inset p-4 flex items-start gap-3 text-xs text-[#4A4E47]">
        <Chrome className="w-4 h-4 text-[#264E36] shrink-0 mt-0.5" />
        <p className="leading-relaxed">
          <span className="font-mono-atlas font-bold text-[#1F2421] uppercase">
            Tip — Continue Across Websites:
          </span>{" "}
          Any Excel folio saved here appears automatically in the{" "}
          <strong>“Continue in Saved Excel Workbook”</strong> dropdown inside your Chrome
          Side Panel so you can keep adding &amp; deduplicating rows from new sites.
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
