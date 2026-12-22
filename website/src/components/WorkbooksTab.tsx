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
        if (active) setError(err instanceof Error ? err.message : "Failed to load folio.");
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
    if (!confirm("Permanently delete this saved Excel folio?")) return;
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

  // Pressed Dataset Spreadsheet Viewer
  if (selectedId) {
    return (
      <div className="space-y-5">
        <button
          type="button"
          onClick={() => onSelect(null)}
          className="inline-flex items-center gap-1.5 font-mono-atlas text-xs uppercase tracking-wider text-[#4A4E47] hover:text-[#1F2421]"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Return to My Folios
        </button>

        {error && (
          <div className="border border-[#9E3329]/40 bg-[#9E3329]/8 px-4 py-3 text-xs text-[#9E3329]">
            {error}
          </div>
        )}

        {loadingPreview || !preview ? (
          <div className="folio-card p-10 text-center font-folio italic text-sm text-[#6E685C]">
            Unfolding Excel folio...
          </div>
        ) : (
          <div className="space-y-5">
            <div className="border-b-2 border-[#1F2421] pb-4 flex flex-wrap items-end justify-between gap-4">
              <div>
                <div className="font-mono-atlas text-xs uppercase tracking-[0.18em] text-[#B56E2B]">
                  Pressed Dataset · {preview.workbook.domains.join(" · ")}
                </div>
                <h1 className="font-folio text-3xl font-bold text-[#1F2421] mt-1">
                  {preview.workbook.name}
                </h1>
                <p className="font-mono-atlas text-xs text-[#6E685C] mt-1">
                  {preview.workbook.filename} · {preview.records.length} rows ·{" "}
                  {formatBytes(preview.workbook.file_size_bytes)}
                </p>
              </div>
              <div className="flex items-center gap-2 font-mono-atlas text-xs">
                <button
                  type="button"
                  onClick={() => void handleDownload(preview.workbook, "csv")}
                  className="atlas-outline-btn px-3 py-2"
                >
                  EXPORT CSV
                </button>
                <button
                  type="button"
                  onClick={() => void handleDownload(preview.workbook, "json")}
                  className="atlas-outline-btn px-3 py-2"
                >
                  JSON
                </button>
                <button
                  type="button"
                  onClick={() => void handleDownload(preview.workbook, "xlsx")}
                  className="atlas-btn inline-flex items-center gap-1.5 px-4 py-2 font-semibold"
                >
                  <Download className="w-3.5 h-3.5" /> DOWNLOAD .XLSX
                </button>
              </div>
            </div>

            {/* Archival Spreadsheet Table */}
            <div className="border border-[#1F2421] bg-[#FFFDF8] overflow-hidden">
              <div className="overflow-x-auto max-h-[65vh]">
                <table className="w-full text-xs font-mono-atlas border-collapse">
                  <thead className="bg-[#1F2421] text-[#FFFDF8] sticky top-0">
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
                  <tbody className="divide-y divide-[#E3DCCB]">
                    {preview.records.map((rec, rowIdx) => (
                      <tr key={rec.id} className="hover:bg-[#F6F1E6]">
                        <td className="px-3 py-2.5 text-[#6E685C]">{rowIdx + 1}</td>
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
                                  className="inline-flex items-center gap-1 text-[#264E36] underline underline-offset-2 hover:text-[#B56E2B] break-all"
                                >
                                  {raw}
                                  <ExternalLink className="w-3 h-3 shrink-0" />
                                </a>
                              ) : display ? (
                                <span className="text-[#1F2421]">{display}</span>
                              ) : (
                                <span className="text-[#8A8374] italic">Unavailable</span>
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

  // Saved Excel Folios Grid
  return (
    <div className="space-y-6">
      <div className="border-b-2 border-[#1F2421] pb-4 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="font-mono-atlas text-xs uppercase tracking-[0.18em] text-[#B56E2B]">
            Chapter II · Pressed Excel Archive
          </div>
          <h1 className="font-folio text-3xl font-bold text-[#1F2421] mt-1">
            My Excel Folios
          </h1>
        </div>

        <div className="relative w-full sm:w-72">
          <Search className="w-4 h-4 text-[#6E685C] absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter folios or domains..."
            className="atlas-input w-full pl-9 pr-3 py-2 text-xs font-mono-atlas"
          />
        </div>
      </div>

      {error && (
        <div className="border border-[#9E3329]/40 bg-[#9E3329]/8 px-4 py-3 text-xs text-[#9E3329]">
          {error}
        </div>
      )}

      {filtered.length === 0 ? (
        <div className="folio-inset p-10 text-center space-y-2">
          <FileSpreadsheet className="w-9 h-9 text-[#9C9484] mx-auto" />
          <div className="font-folio text-lg font-bold text-[#1F2421]">
            No saved folios found
          </div>
          <p className="text-xs text-[#6E685C] max-w-md mx-auto leading-relaxed">
            Run a research expedition in the Chrome Side Panel and tick{" "}
            <strong>“Also save Excel workbook to my account”</strong> to archive it here
            and continue appending rows across other websites later.
          </p>
        </div>
      ) : (
        <div className="grid md:grid-cols-2 gap-5">
          {filtered.map((wb) => (
            <div
              key={wb.id}
              className="border border-[#1F2421] bg-[#FAF6EC] p-5 flex flex-col justify-between gap-4 shadow-[4px_4px_0px_#DDD5C3]"
            >
              <div className="space-y-2.5">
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
                        className="atlas-input flex-1 px-2.5 py-1 text-sm"
                      />
                      <button
                        type="button"
                        onClick={() => void handleRename(wb.id)}
                        className="p-1 text-[#264E36]"
                      >
                        <Check className="w-4 h-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setRenamingId(null)}
                        className="p-1 text-[#6E685C]"
                      >
                        <X className="w-4 h-4" />
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => onSelect(wb.id)}
                      className="font-folio text-xl font-bold text-[#1F2421] hover:text-[#264E36] text-left"
                    >
                      {wb.name}
                    </button>
                  )}

                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      type="button"
                      title="Rename folio"
                      onClick={() => {
                        setRenamingId(wb.id);
                        setRenameValue(wb.name);
                      }}
                      className="p-1.5 text-[#6E685C] hover:text-[#1F2421]"
                    >
                      <Edit2 className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      title="Delete folio"
                      onClick={() => void handleDelete(wb.id)}
                      className="p-1.5 text-[#6E685C] hover:text-[#9E3329]"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                <p className="font-folio italic text-xs text-[#4A4E47] line-clamp-2">
                  {wb.objective}
                </p>

                <div className="flex flex-wrap gap-1.5 pt-1 font-mono-atlas text-[11px]">
                  <span className="bg-[#264E36]/12 text-[#264E36] border border-[#264E36]/25 px-2 py-0.5 font-semibold">
                    {wb.record_count} rows
                  </span>
                  <span className="bg-[#FFFDF8] text-[#6E685C] border border-[#D4CBB7] px-2 py-0.5">
                    {formatBytes(wb.file_size_bytes)}
                  </span>
                  {wb.domains.map((dom) => (
                    <span
                      key={dom}
                      className="bg-[#FFFDF8] text-[#B56E2B] border border-[#B56E2B]/35 px-2 py-0.5"
                    >
                      {dom}
                    </span>
                  ))}
                </div>
              </div>

              <div className="flex items-center gap-2 pt-3 border-t border-[#D4CBB7] font-mono-atlas text-xs">
                <button
                  type="button"
                  onClick={() => onSelect(wb.id)}
                  className="atlas-outline-btn flex-1 py-2 font-semibold"
                >
                  OPEN SPREADSHEET
                </button>
                <button
                  type="button"
                  onClick={() => void handleDownload(wb, "xlsx")}
                  className="atlas-btn inline-flex items-center gap-1.5 px-3.5 py-2 font-semibold"
                >
                  <Download className="w-3.5 h-3.5" /> .XLSX
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
