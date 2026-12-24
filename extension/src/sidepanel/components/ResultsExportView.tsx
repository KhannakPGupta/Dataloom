import { useState } from "react";
import { Download, FileSpreadsheet, Trash2, Check, Edit3 } from "lucide-react";
import type { ExportFormat, TaskSessionState } from "../../shared/types";

const MAX_PREVIEW_ROWS = 100;

interface ResultsExportViewProps {
  task: TaskSessionState;
  onDownload: (
    format: ExportFormat,
    filename: string,
    autoForget: boolean
  ) => Promise<void>;
  onUpdateCell: (
    recordId: string,
    colKey: string,
    value: string
  ) => Promise<void>;
  onDeleteRecord: (recordId: string) => Promise<void>;
}

export function ResultsExportView({
  task,
  onDownload,
  onUpdateCell,
  onDeleteRecord,
}: ResultsExportViewProps) {
  const defaultName = task.schema_def.dataset_name
    .replace(/[^a-zA-Z0-9\s_-]+/g, "")
    .trim()
    .replace(/\s+/g, "_");

  const [filename, setFilename] = useState(defaultName || "Dataloom_Research");
  const [autoForget, setAutoForget] = useState(true);
  const [exporting, setExporting] = useState<ExportFormat | null>(null);
  const [downloadStatus, setDownloadStatus] = useState<string | null>(null);
  const [editingCell, setEditingCell] = useState<{
    recordId: string;
    colKey: string;
    value: string;
  } | null>(null);

  async function triggerExport(fmt: ExportFormat) {
    setExporting(fmt);
    setDownloadStatus(null);
    try {
      await onDownload(fmt, filename, autoForget);
      if (!autoForget) {
        setDownloadStatus(
          `Downloaded ${filename}.${fmt} directly to your computer. Zero data is stored online.`
        );
      }
    } catch (err) {
      setDownloadStatus(err instanceof Error ? err.message : "Export failed.");
    } finally {
      setExporting(null);
    }
  }

  async function commitEdit() {
    if (!editingCell) return;
    await onUpdateCell(editingCell.recordId, editingCell.colKey, editingCell.value);
    setEditingCell(null);
  }

  const visibleCols = task.schema_def.columns.slice(0, 6);
  const previewRecords = task.records.slice(0, MAX_PREVIEW_ROWS);
  const isTruncatedPreview = task.records.length > MAX_PREVIEW_ROWS;

  return (
    <div className="space-y-3">
      <div className="ext-card p-3 space-y-2.5">
        <div className="flex items-center gap-1.5 border-b border-[#E3DCCB] pb-1.5">
          <FileSpreadsheet className="w-4 h-4 text-[#264E36]" />
          <h3 className="font-mono-atlas text-[11px] font-bold text-[#1F2421] uppercase tracking-wider">
            Download Spreadsheet ({task.records.length.toLocaleString()} records)
          </h3>
        </div>

        <div>
          <label className="block font-mono-atlas text-[10px] uppercase text-[#6E685C] mb-1">
            File Name
          </label>
          <input
            type="text"
            value={filename}
            onChange={(e) => setFilename(e.target.value)}
            placeholder="Agricultural_Hoses_Research"
            className="ext-input w-full px-2.5 py-1.5 text-xs font-mono-atlas"
          />
        </div>

        <label className="flex items-start gap-2 text-[11px] text-[#3B3F39] cursor-pointer">
          <input
            type="checkbox"
            checked={autoForget}
            onChange={(e) => setAutoForget(e.target.checked)}
            className="mt-0.5 accent-[#264E36]"
          />
          <span>
            Auto-forget prompt &amp; extracted data immediately after download (zero storage)
          </span>
        </label>

        <div className="grid grid-cols-2 gap-1.5 font-mono-atlas">
          <button
            type="button"
            disabled={exporting !== null || task.records.length === 0}
            onClick={() => triggerExport("xlsx")}
            className="ext-btn col-span-2 inline-flex items-center justify-center gap-1.5 text-xs font-semibold uppercase py-2"
          >
            <Download className="w-3.5 h-3.5" />
            {exporting === "xlsx" ? "Generating Excel..." : "Download Excel (.xlsx)"}
          </button>
          <button
            type="button"
            disabled={exporting !== null || task.records.length === 0}
            onClick={() => triggerExport("csv")}
            className="border border-[#1F2421] bg-[#FFFDF8] hover:bg-[#EFE8D8] disabled:opacity-45 text-[#1F2421] text-[11px] font-semibold uppercase py-1.5"
          >
            {exporting === "csv" ? "..." : "Export CSV"}
          </button>
          <button
            type="button"
            disabled={exporting !== null || task.records.length === 0}
            onClick={() => triggerExport("json")}
            className="border border-[#1F2421] bg-[#FFFDF8] hover:bg-[#EFE8D8] disabled:opacity-45 text-[#1F2421] text-[11px] font-semibold uppercase py-1.5"
          >
            {exporting === "json" ? "..." : "Export JSON"}
          </button>
        </div>

        {downloadStatus && (
          <div className="bg-[#264E36]/10 border border-[#264E36]/30 px-2.5 py-1.5 text-[11px] text-[#1E3E2B]">
            {downloadStatus}
          </div>
        )}
      </div>

      {/* Live Records Preview & Inline Edit (capped at 100 rows in UI for 10,000-row smoothness) */}
      <div className="ext-card p-3 space-y-2">
        <div className="flex items-center justify-between">
          <h3 className="font-mono-atlas text-[11px] font-bold text-[#1F2421] uppercase tracking-wider">
            Collected Records
          </h3>
          <span className="font-mono-atlas text-[10px] text-[#6E685C]">
            {isTruncatedPreview
              ? `First ${MAX_PREVIEW_ROWS} of ${task.records.length.toLocaleString()}`
              : "Click cell to edit"}
          </span>
        </div>

        {isTruncatedPreview && (
          <div className="bg-[#FAF6EC] border border-[#D4CBB7] px-2 py-1 font-mono-atlas text-[10px] text-[#4A4E47]">
            Preview shows the first {MAX_PREVIEW_ROWS} rows to keep Chrome fast. All{" "}
            <strong>{task.records.length.toLocaleString()}</strong> rows are included in your Excel file.
          </div>
        )}

        {task.records.length === 0 ? (
          <p className="text-xs text-[#6E685C] py-4 text-center">
            No matching records extracted yet.
          </p>
        ) : (
          <div className="overflow-x-auto max-h-64 overflow-y-auto border border-[#1F2421]">
            <table className="w-full text-[11px] font-mono-atlas border-collapse">
              <thead className="bg-[#1F2421] text-[#FFFDF8] sticky top-0">
                <tr>
                  {visibleCols.map((col) => (
                    <th
                      key={col.key}
                      className="text-left font-semibold px-2 py-1.5 whitespace-nowrap"
                    >
                      {col.label}
                    </th>
                  ))}
                  <th className="w-7" />
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E3DCCB]">
                {previewRecords.map((rec) => (
                  <tr key={rec.id} className="hover:bg-[#F6F1E6]">
                    {visibleCols.map((col) => {
                      const val = rec.data[col.key];
                      const displayVal = Array.isArray(val)
                        ? val.join(", ")
                        : val === null || val === undefined
                        ? ""
                        : String(val);

                      const isEditing =
                        editingCell?.recordId === rec.id &&
                        editingCell?.colKey === col.key;

                      return (
                        <td
                          key={col.key}
                          className="px-2 py-1.5 max-w-[140px] truncate align-top"
                          title={displayVal || "Unavailable"}
                        >
                          {isEditing ? (
                            <div className="flex items-center gap-1">
                              <input
                                autoFocus
                                value={editingCell.value}
                                onChange={(e) =>
                                  setEditingCell({ ...editingCell, value: e.target.value })
                                }
                                onKeyDown={(e) => {
                                  if (e.key === "Enter") void commitEdit();
                                  if (e.key === "Escape") setEditingCell(null);
                                }}
                                className="ext-input w-24 px-1 py-0.5 text-[11px]"
                              />
                              <button
                                type="button"
                                onClick={() => void commitEdit()}
                                className="text-[#264E36]"
                              >
                                <Check className="w-3 h-3" />
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              onClick={() =>
                                setEditingCell({
                                  recordId: rec.id,
                                  colKey: col.key,
                                  value: displayVal,
                                })
                              }
                              className="text-left w-full group inline-flex items-center gap-1"
                            >
                              <span
                                className={
                                  displayVal
                                    ? "text-[#1F2421] truncate"
                                    : "text-[#8A8374] italic"
                                }
                              >
                                {displayVal || "Unavailable"}
                              </span>
                              <Edit3 className="w-2.5 h-2.5 text-[#9C9484] opacity-0 group-hover:opacity-100 shrink-0" />
                            </button>
                          )}
                        </td>
                      );
                    })}
                    <td className="px-1 py-1.5 text-center">
                      <button
                        type="button"
                        onClick={() => void onDeleteRecord(rec.id)}
                        title="Remove row"
                        className="text-[#6E685C] hover:text-[#9E3329]"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
