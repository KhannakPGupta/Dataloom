import { useEffect, useState } from "react";
import {
  Download,
  Trash2,
  Check,
  Edit3,
  ChevronDown,
  ChevronUp,
  Search,
} from "lucide-react";
import type { ExportFormat, TaskSessionState } from "../../shared/types";

const MAX_PREVIEW_ROWS = 100;

interface ResultsExportViewProps {
  task: TaskSessionState;
  onDownload: (
    format: ExportFormat,
    filename: string,
    autoForget: boolean,
    includeImages: boolean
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

  const [filename, setFilename] = useState(defaultName || "Dataloom_Export");
  const [autoForget, setAutoForget] = useState(true);
  const [includeImages, setIncludeImages] = useState(true);
  const [showTable, setShowTable] = useState(false);
  const [filterQuery, setFilterQuery] = useState("");
  const [exporting, setExporting] = useState<ExportFormat | null>(null);
  const [downloadStatus, setDownloadStatus] = useState<string | null>(null);
  const [editingCell, setEditingCell] = useState<{
    recordId: string;
    colKey: string;
    value: string;
  } | null>(null);

  useEffect(() => {
    setFilename(defaultName || "Dataloom_Export");
    setFilterQuery("");
  }, [task.id, defaultName]);

  const imageCount = task.records.filter((r) => Boolean(r.image_url)).length;

  async function triggerExport(fmt: ExportFormat) {
    setExporting(fmt);
    setDownloadStatus(null);
    try {
      await onDownload(fmt, filename, autoForget, includeImages && imageCount > 0);
      if (!autoForget) {
        setDownloadStatus(`Saved ${filename}.${fmt} directly to your computer.`);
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

  const visibleCols = task.schema_def.columns;
  const normalizedFilter = filterQuery.trim().toLowerCase();
  const filteredRecords = normalizedFilter
    ? task.records.filter((rec) =>
        visibleCols.some((col) => {
          const val = rec.data[col.key];
          if (val === null || val === undefined) return false;
          const str = Array.isArray(val) ? val.join(" ") : String(val);
          return str.toLowerCase().includes(normalizedFilter);
        })
      )
    : task.records;
  const previewRecords = filteredRecords.slice(0, MAX_PREVIEW_ROWS);
  const isTruncatedPreview = filteredRecords.length > MAX_PREVIEW_ROWS;

  return (
    <div className="space-y-3">
      {/* Clean Download Card */}
      <div className="silk-card p-4 space-y-3">
        <div className="flex items-center rounded-xl px-3 py-2 bg-[#F7EFE7] border border-[#E5D4C3]">
          <input
            type="text"
            value={filename}
            onChange={(e) => setFilename(e.target.value)}
            placeholder="Dataloom_Export"
            className="flex-1 min-w-0 bg-transparent text-xs font-medium text-[#261C17] outline-none"
          />
          <span className="text-xs font-semibold text-[#A64B2A] pl-2">.xlsx</span>
        </div>

        <div className="space-y-1.5">
          {imageCount > 0 && (
            <label className="flex items-center gap-2 text-[11px] text-[#6E5446] cursor-pointer select-none">
              <input
                type="checkbox"
                checked={includeImages}
                onChange={(e) => setIncludeImages(e.target.checked)}
                className="accent-[#A64B2A] rounded"
              />
              <span>
                {task.records.length > 400
                  ? "Include image links in Excel"
                  : "Embed thumbnails in Excel"}{" "}
                <span className="text-[#9A7E6E]">
                  ({imageCount.toLocaleString()} found)
                </span>
              </span>
            </label>
          )}

          <label className="flex items-center gap-2 text-[11px] text-[#6E5446] cursor-pointer select-none">
            <input
              type="checkbox"
              checked={autoForget}
              onChange={(e) => setAutoForget(e.target.checked)}
              className="accent-[#A64B2A] rounded"
            />
            <span>Clear data immediately after download</span>
          </label>
        </div>

        <button
          type="button"
          disabled={exporting !== null || task.records.length === 0}
          onClick={() => triggerExport("xlsx")}
          className="silk-btn w-full inline-flex items-center justify-center gap-2 text-xs font-semibold py-2.5"
        >
          <Download className="w-3.5 h-3.5" />
          {exporting === "xlsx"
            ? includeImages && imageCount > 0
              ? "Embedding images & building Excel…"
              : "Preparing Excel…"
            : `Download Excel (${task.records.length.toLocaleString()} rows)`}
        </button>

        <div className="flex items-center justify-between text-[11px] text-[#7A6052] pt-0.5">
          <div className="flex items-center gap-3">
            <button
              type="button"
              disabled={exporting !== null || task.records.length === 0}
              onClick={() => triggerExport("csv")}
              className="hover:text-[#A64B2A] disabled:opacity-40 transition"
            >
              {exporting === "csv" ? "Exporting…" : "Export CSV"}
            </button>
            <span className="text-[#D4BEA9]">·</span>
            <button
              type="button"
              disabled={exporting !== null || task.records.length === 0}
              onClick={() => triggerExport("json")}
              className="hover:text-[#A64B2A] disabled:opacity-40 transition"
            >
              {exporting === "json" ? "Exporting…" : "Export JSON"}
            </button>
          </div>

          {task.records.length > 0 && (
            <button
              type="button"
              onClick={() => setShowTable((v) => !v)}
              className="inline-flex items-center gap-0.5 font-medium text-[#261C17] hover:text-[#A64B2A] transition"
            >
              {showTable ? "Hide table" : "Preview rows"}
              {showTable ? (
                <ChevronUp className="w-3 h-3" />
              ) : (
                <ChevronDown className="w-3 h-3" />
              )}
            </button>
          )}
        </div>

        {downloadStatus && (
          <div className="rounded-xl bg-[#2E7D54]/10 border border-[#2E7D54]/25 px-3 py-2 text-[11px] text-[#1E5638]">
            {downloadStatus}
          </div>
        )}
      </div>

      {/* Expandable Preview & Inline Edit Table */}
      {showTable && task.records.length > 0 && (
        <div className="silk-card p-3.5 space-y-2">
          <div className="flex items-center justify-between text-[11px] text-[#7A6052]">
            <span className="font-medium text-[#261C17]">
              Collected Rows ({filteredRecords.length.toLocaleString()}
              {normalizedFilter ? ` of ${task.records.length.toLocaleString()}` : ""})
            </span>
            <span>
              {isTruncatedPreview
                ? `Showing first ${MAX_PREVIEW_ROWS}`
                : "Click cell to edit"}
            </span>
          </div>

          <div className="relative">
            <Search className="w-3 h-3 text-[#9A7E6E] absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={filterQuery}
              onChange={(e) => setFilterQuery(e.target.value)}
              placeholder="Filter preview rows…"
              className="silk-input w-full pl-7 pr-2.5 py-1 text-[11px]"
            />
          </div>

          <div className="overflow-x-auto max-h-60 overflow-y-auto rounded-xl border border-[#E5D4C3] bg-white/90">
            <table className="w-full text-[11px] border-collapse">
              <thead className="bg-[#F4E8DC] text-[#4A382E] sticky top-0">
                <tr>
                  {imageCount > 0 && (
                    <th className="text-left font-semibold px-2 py-2 whitespace-nowrap border-b border-[#E5D4C3] w-10">
                      Img
                    </th>
                  )}
                  {visibleCols.map((col) => (
                    <th
                      key={col.key}
                      className="text-left font-semibold px-2.5 py-2 whitespace-nowrap border-b border-[#E5D4C3]"
                    >
                      {col.label}
                    </th>
                  ))}
                  <th className="w-7 border-b border-[#E5D4C3]" />
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F0E4D8]">
                {previewRecords.map((rec) => (
                  <tr key={rec.id} className="hover:bg-[#FBF7F2]">
                    {imageCount > 0 && (
                      <td className="px-2 py-1.5 align-top">
                        {rec.image_url ? (
                          <img
                            src={rec.image_url}
                            alt=""
                            loading="lazy"
                            className="w-7 h-7 object-contain rounded border border-[#E5D4C3] bg-white"
                          />
                        ) : (
                          <span className="text-[#C4ADA0]">—</span>
                        )}
                      </td>
                    )}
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
                          className="px-2.5 py-1.5 max-w-[140px] truncate align-top"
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
                                className="silk-input w-24 px-1.5 py-0.5 text-[11px]"
                              />
                              <button
                                type="button"
                                onClick={() => void commitEdit()}
                                className="text-[#2E7D54]"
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
                                    ? "text-[#261C17] truncate"
                                    : "text-[#B0998A] italic"
                                }
                              >
                                {displayVal || "—"}
                              </span>
                              <Edit3 className="w-2.5 h-2.5 text-[#B89B8B] opacity-0 group-hover:opacity-100 shrink-0" />
                            </button>
                          )}
                        </td>
                      );
                    })}
                    <td className="px-1.5 py-1.5 text-center">
                      <button
                        type="button"
                        onClick={() => void onDeleteRecord(rec.id)}
                        title="Remove row"
                        className="text-[#9A7E6E] hover:text-[#B84237]"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
