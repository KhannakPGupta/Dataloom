import { useEffect, useState } from "react";
import {
  Search,
  FileSpreadsheet,
  Download,
  Trash2,
  Edit2,
  Check,
  X,
  ArrowLeft,
  ExternalLink,
} from "lucide-react";
import { webApi } from "../lib/api";
import type {
  ExportFormat,
  SavedWorkbookMeta,
  WorkbookPreviewResponse,
} from "../lib/types";

interface WorkbooksTabProps {
  workbooks: SavedWorkbookMeta[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onRefresh: () => Promise<void>;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function WorkbooksTab({
  workbooks,
  selectedId,
  onSelect,
  onRefresh,
}: WorkbooksTabProps) {
  const [query, setQuery] = useState("");
  const [preview, setPreview] = useState<WorkbookPreviewResponse | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedId) {
      setPreview(null);
      return;
    }
    let active = true;
    setLoadingPreview(true);
    setError(null);
    webApi
      .getWorkbookPreview(selectedId)
      .then((data) => {
        if (active) setPreview(data);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load workbook.");
      })
      .finally(() => {
        if (active) setLoadingPreview(false);
      });
    return () => {
      active = false;
    };
  }, [selectedId]);

  const filtered = workbooks.filter((wb) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return (
      wb.name.toLowerCase().includes(q) ||
      wb.filename.toLowerCase().includes(q) ||
      wb.objective.toLowerCase().includes(q) ||
      wb.domains.some((d) => d.toLowerCase().includes(q))
    );
  });

  async function handleRename(id: string) {
    if (!renameValue.trim()) return;
    try {
      await webApi.renameWorkbook(id, { name: renameValue.trim() });
      setRenamingId(null);
      await onRefresh();
      if (selectedId === id) {
        const latest = await webApi.getWorkbookPreview(id);
        setPreview(latest);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rename failed.");
    }
  }

  async function handleDelete(id: string) {
    if (!confirm("Permanently delete this saved Excel workbook?")) return;
    try {
      await webApi.deleteWorkbook(id);
      if (selectedId === id) onSelect(null);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed.");
    }
  }

  async function handleDownload(wb: SavedWorkbookMeta, fmt: ExportFormat) {
    try {
      await webApi.downloadWorkbook(wb.id, fmt, wb.filename);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed.");
    }
  }

  // Spreadsheet Detail View
  if (selectedId) {
    return (
      <div className="space-y-4">
        <button
          type="button"
          onClick={() => onSelect(null)}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="w-4 h-4" /> Back to My Workbooks
        </button>

        {error && (
          <div className="rounded-xl bg-rose-50 border border-rose-200 px-4 py-3 text-sm text-rose-700">
            {error}
          </div>
        )}

        {loadingPreview || !preview ? (
          <div className="rounded-2xl bg-white border border-slate-200 p-10 text-center text-sm text-slate-500">
            Reading Excel workbook...
          </div>
        ) : (
          <div className="space-y-4">
            <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs flex flex-wrap items-center justify-between gap-4">
              <div>
                <h1 className="text-xl font-bold text-slate-900">
                  {preview.workbook.name}
                </h1>
                <p className="text-xs text-slate-500 mt-1">
                  {preview.workbook.filename} • {preview.records.length} rows •{" "}
                  {formatBytes(preview.workbook.file_size_bytes)} • Sources:{" "}
                  {preview.workbook.domains.join(", ")}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => void handleDownload(preview.workbook, "xlsx")}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 px-3.5 py-2 text-xs font-semibold text-white"
                >
                  <Download className="w-4 h-4" /> Download .xlsx
                </button>
                <button
                  type="button"
                  onClick={() => void handleDownload(preview.workbook, "csv")}
                  className="rounded-lg border border-slate-300 hover:bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700"
                >
                  CSV
                </button>
                <button
                  type="button"
                  onClick={() => void handleDownload(preview.workbook, "json")}
                  className="rounded-lg border border-slate-300 hover:bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700"
                >
                  JSON
                </button>
              </div>
            </div>

            {/* Spreadsheet-Like Preview Grid */}
            <div className="rounded-2xl bg-white border border-slate-200 shadow-xs overflow-hidden">
              <div className="overflow-x-auto max-h-[65vh]">
                <table className="w-full text-xs border-collapse">
                  <thead className="bg-slate-900 text-white sticky top-0">
                    <tr>
                      <th className="px-3 py-2.5 text-left font-semibold w-10">#</th>
                      {preview.columns.map((col) => (
                        <th
                          key={col.key}
                          className="px-3 py-2.5 text-left font-semibold whitespace-nowrap"
                        >
                          {col.label}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {preview.records.map((rec, rowIdx) => (
                      <tr key={rec.id} className="hover:bg-slate-50">
                        <td className="px-3 py-2.5 text-slate-400 font-mono">
                          {rowIdx + 1}
                        </td>
                        {preview.columns.map((col) => {
                          const raw = rec.data[col.key];
                          const isUrl =
                            typeof raw === "string" && /^https?:\/\//i.test(raw);
                          const display = Array.isArray(raw)
                            ? raw.join("\n")
                            : raw === null || raw === undefined
                            ? ""
                            : String(raw);

                          return (
                            <td
                              key={col.key}
                              className="px-3 py-2.5 align-top max-w-xs whitespace-pre-wrap"
                            >
                              {isUrl ? (
                                <a
                                  href={raw}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="inline-flex items-center gap-1 text-indigo-600 hover:underline break-all"
                                >
                                  {raw}
                                  <ExternalLink className="w-3 h-3 shrink-0" />
                                </a>
                              ) : display ? (
                                <span className="text-slate-800">{display}</span>
                              ) : (
                                <span className="text-slate-400 italic">Unavailable</span>
                              )}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
      </div>
    );
  }

  // Saved Workbooks List View
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">My Excel Workbooks</h1>
          <p className="text-sm text-slate-500 mt-1">
            Preview, re-download, or continue researching inside any saved{" "}
            <code>.xlsx</code> workbook from the Chrome Side Panel.
          </p>
        </div>

        <div className="relative w-full sm:w-72">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search workbooks or domains..."
            className="w-full rounded-xl border border-slate-300 bg-white pl-9 pr-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>
      </div>

      {error && (
        <div className="rounded-xl bg-rose-50 border border-rose-200 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      {filtered.length === 0 ? (
        <div className="rounded-2xl bg-white border border-slate-200 p-10 text-center space-y-2">
          <FileSpreadsheet className="w-10 h-10 text-slate-300 mx-auto" />
          <div className="text-sm font-semibold text-slate-700">
            No saved workbooks found
          </div>
          <p className="text-xs text-slate-500 max-w-md mx-auto">
            Run a research task in the Dataloom Chrome Side Panel and tick{" "}
            <strong>"Also save Excel workbook to my account"</strong> so you can view it
            here or continue appending records from other websites later.
          </p>
        </div>
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {filtered.map((wb) => (
            <div
              key={wb.id}
              className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs flex flex-col justify-between gap-4"
            >
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  {renamingId === wb.id ? (
                    <div className="flex items-center gap-1.5 flex-1">
                      <input
                        autoFocus
                        value={renameValue}
                        onChange={(e) => setRenameValue(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") void handleRename(wb.id);
                          if (e.key === "Escape") setRenamingId(null);
                        }}
                        className="flex-1 rounded-lg border border-indigo-400 px-2.5 py-1 text-sm"
                      />
                      <button
                        type="button"
                        onClick={() => void handleRename(wb.id)}
                        className="p-1 text-emerald-600"
                      >
                        <Check className="w-4 h-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setRenamingId(null)}
                        className="p-1 text-slate-400"
                      >
                        <X className="w-4 h-4" />
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => onSelect(wb.id)}
                      className="text-base font-bold text-slate-900 hover:text-indigo-600 text-left"
                    >
                      {wb.name}
                    </button>
                  )}

                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      type="button"
                      title="Rename workbook"
                      onClick={() => {
                        setRenamingId(wb.id);
                        setRenameValue(wb.name);
                      }}
                      className="p-1.5 text-slate-400 hover:text-slate-700"
                    >
                      <Edit2 className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      title="Delete workbook"
                      onClick={() => void handleDelete(wb.id)}
                      className="p-1.5 text-slate-400 hover:text-rose-600"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                <p className="text-xs text-slate-600 line-clamp-2">{wb.objective}</p>

                <div className="flex flex-wrap gap-1.5 pt-1">
                  <span className="text-[11px] font-semibold bg-emerald-50 text-emerald-700 px-2 py-0.5 rounded-full">
                    {wb.record_count} rows
                  </span>
                  <span className="text-[11px] bg-slate-100 text-slate-600 px-2 py-0.5 rounded-full">
                    {formatBytes(wb.file_size_bytes)}
                  </span>
                  {wb.domains.map((dom) => (
                    <span
                      key={dom}
                      className="text-[11px] bg-indigo-50 text-indigo-700 px-2 py-0.5 rounded-full"
                    >
                      {dom}
                    </span>
                  ))}
                </div>
              </div>

              <div className="flex items-center gap-2 pt-3 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => onSelect(wb.id)}
                  className="flex-1 rounded-lg border border-slate-300 hover:bg-slate-50 py-2 text-xs font-semibold text-slate-700"
                >
                  Open Spreadsheet View
                </button>
                <button
                  type="button"
                  onClick={() => void handleDownload(wb, "xlsx")}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 px-3.5 py-2 text-xs font-semibold text-white"
                >
                  <Download className="w-3.5 h-3.5" /> .xlsx
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
