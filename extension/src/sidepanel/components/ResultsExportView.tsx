import { useState } from "react";
import { Download, FileSpreadsheet, Trash2, Check, Edit3 } from "lucide-react";
import type { ExportFormat, TaskSessionState } from "../../shared/types";

interface ResultsExportViewProps {
  task: TaskSessionState;
  onDownload: (
    format: ExportFormat,
    filename: string,
    saveToAccount: boolean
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
  const [saveToAccount, setSaveToAccount] = useState(Boolean(task.continue_workbook_id));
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
      await onDownload(fmt, filename, saveToAccount);
      setDownloadStatus(
        `Downloaded ${filename}.${fmt} to your computer${
          saveToAccount ? " & saved to your Dataloom account" : ""
        }.`
      );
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

  return (
    <div className="space-y-3">
      {/* Export Controls Card */}
      <div className="rounded-xl bg-white border border-slate-200 p-3 shadow-xs space-y-2.5">
        <div className="flex items-center gap-1.5">
          <FileSpreadsheet className="w-4 h-4 text-emerald-600" />
          <h3 className="text-xs font-bold text-slate-900 uppercase tracking-wide">
            Download Spreadsheet ({task.records.length} records)
          </h3>
        </div>

        <div>
          <label className="block text-[11px] font-medium text-slate-600 mb-1">
            File Name
          </label>
          <input
            type="text"
            value={filename}
            onChange={(e) => setFilename(e.target.value)}
            placeholder="Agricultural_Hoses_Research"
            className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs focus:outline-none focus:ring-1 focus:ring-indigo-500"
          />
        </div>

        <label className="flex items-center gap-2 text-[11px] text-slate-700 cursor-pointer">
          <input
            type="checkbox"
            checked={saveToAccount}
            onChange={(e) => setSaveToAccount(e.target.checked)}
            className="rounded border-slate-300 text-indigo-600"
          />
          <span>
            {task.continue_workbook_id
              ? "Update this saved Excel workbook in my account"
              : "Also save Excel workbook to my account (so I can continue later)"}
          </span>
        </label>

        <div className="grid grid-cols-2 gap-1.5">
          <button
            type="button"
            disabled={exporting !== null || task.records.length === 0}
            onClick={() => triggerExport("xlsx")}
            className="col-span-2 inline-flex items-center justify-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-xs font-semibold py-2 transition"
          >
            <Download className="w-4 h-4" />
            {exporting === "xlsx" ? "Generating Excel..." : "Download Excel (.xlsx)"}
          </button>
          <button
            type="button"
            disabled={exporting !== null || task.records.length === 0}
            onClick={() => triggerExport("csv")}
            className="rounded-lg border border-slate-300 hover:bg-slate-50 disabled:opacity-50 text-slate-700 text-xs font-medium py-1.5"
          >
            {exporting === "csv" ? "..." : "Export CSV"}
          </button>
          <button
            type="button"
            disabled={exporting !== null || task.records.length === 0}
            onClick={() => triggerExport("json")}
            className="rounded-lg border border-slate-300 hover:bg-slate-50 disabled:opacity-50 text-slate-700 text-xs font-medium py-1.5"
          >
            {exporting === "json" ? "..." : "Export JSON"}
          </button>
        </div>

        {downloadStatus && (
          <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-2.5 py-1.5 text-[11px] text-emerald-800">
            {downloadStatus}
          </div>
        )}
      </div>

      {/* Live Records Preview & Inline Edit */}
      <div className="rounded-xl bg-white border border-slate-200 p-3 shadow-xs space-y-2">
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-bold text-slate-900 uppercase tracking-wide">
            Collected Records Preview
          </h3>
          <span className="text-[10px] text-slate-500">Click any cell to edit</span>
        </div>

        {task.records.length === 0 ? (
          <p className="text-xs text-slate-500 py-4 text-center">
            No matching records extracted yet.
          </p>
        ) : (
          <div className="overflow-x-auto max-h-64 overflow-y-auto border border-slate-200 rounded-lg">
            <table className="w-full text-[11px] border-collapse">
              <thead className="bg-slate-100 sticky top-0">
                <tr>
                  {visibleCols.map((col) => (
                    <th
                      key={col.key}
                      className="text-left font-semibold text-slate-700 px-2 py-1.5 border-b border-slate-200 whitespace-nowrap"
                    >
                      {col.label}
                    </th>
                  ))}
                  <th className="w-7 border-b border-slate-200" />
                </tr>
              </thead>
              <tbody>
                {task.records.map((rec) => (
                  <tr key={rec.id} className="border-b border-slate-100 hover:bg-slate-50">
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
                                className="w-24 rounded border border-indigo-400 px-1 py-0.5 text-[11px]"
                              />
                              <button
                                type="button"
                                onClick={() => void commitEdit()}
                                className="text-emerald-600"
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
                                    ? "text-slate-800 truncate"
                                    : "text-slate-400 italic"
                                }
                              >
                                {displayVal || "Unavailable"}
                              </span>
                              <Edit3 className="w-2.5 h-2.5 text-slate-300 opacity-0 group-hover:opacity-100 shrink-0" />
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
                        className="text-slate-400 hover:text-rose-600"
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
