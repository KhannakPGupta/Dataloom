import { useState } from "react";
import { Search, Trash2, ExternalLink } from "lucide-react";
import { webApi } from "../lib/api";
import type { ResearchHistoryEntry } from "../lib/types";

interface HistoryTabProps {
  history: ResearchHistoryEntry[];
  onRefresh: () => Promise<void>;
}

export function HistoryTab({ history, onRefresh }: HistoryTabProps) {
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");

  const filtered = history.filter((item) => {
    if (statusFilter !== "all" && item.status !== statusFilter) return false;
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return (
      item.objective.toLowerCase().includes(q) ||
      item.domain.toLowerCase().includes(q) ||
      (item.export_filename || "").toLowerCase().includes(q)
    );
  });

  async function handleDelete(id: string) {
    await webApi.deleteHistory(id);
    await onRefresh();
  }

  return (
    <div className="space-y-6">
      <div className="border-b-2 border-[#1F2421] pb-4 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="font-mono-atlas text-xs uppercase tracking-[0.18em] text-[#B56E2B]">
            Chapter III · Chronological Record
          </div>
          <h1 className="font-folio text-3xl font-bold text-[#1F2421] mt-1">
            Expedition Log
          </h1>
        </div>

        <div className="flex items-center gap-2 w-full sm:w-auto font-mono-atlas text-xs">
          <div className="relative flex-1 sm:w-60">
            <Search className="w-3.5 h-3.5 text-[#6E685C] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter prompt or domain..."
              className="atlas-input w-full pl-8 pr-3 py-2"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="atlas-input px-3 py-2"
          >
            <option value="all">All statuses</option>
            <option value="completed">Completed</option>
            <option value="stopped">Stopped</option>
            <option value="paused">Paused</option>
            <option value="running">Running</option>
          </select>
        </div>
      </div>

      <div className="border border-[#1F2421] bg-[#FFFDF8] overflow-hidden">
        {filtered.length === 0 ? (
          <div className="p-10 text-center font-folio italic text-sm text-[#6E685C]">
            No matching expedition entries recorded yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs border-collapse">
              <thead className="bg-[#1F2421] text-[#FFFDF8] font-mono-atlas uppercase">
                <tr>
                  <th className="px-4 py-3 text-left">Objective</th>
                  <th className="px-4 py-3 text-left">Website</th>
                  <th className="px-4 py-3 text-left">Status</th>
                  <th className="px-4 py-3 text-right">Pages</th>
                  <th className="px-4 py-3 text-right">Records</th>
                  <th className="px-4 py-3 text-left">Export</th>
                  <th className="px-4 py-3 w-10" />
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E3DCCB]">
                {filtered.map((item) => (
                  <tr key={item.id} className="hover:bg-[#F6F1E6]">
                    <td className="px-4 py-3 max-w-md">
                      <div className="font-medium text-[#1F2421] line-clamp-2">
                        {item.objective}
                      </div>
                      {item.error_summary && (
                        <div className="font-mono-atlas text-[11px] text-[#9E3329] mt-0.5 line-clamp-1">
                          {item.error_summary}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap font-mono-atlas">
                      <a
                        href={item.start_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[#264E36] hover:text-[#B56E2B] underline underline-offset-2"
                      >
                        {item.domain}
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap font-mono-atlas">
                      <span className="uppercase px-2 py-0.5 bg-[#EFE8D8] border border-[#D4CBB7] text-[#4A4E47]">
                        {item.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right font-mono-atlas">
                      {item.pages_visited}
                    </td>
                    <td className="px-4 py-3 text-right font-mono-atlas font-bold text-[#264E36]">
                      {item.records_extracted}
                    </td>
                    <td className="px-4 py-3 font-mono-atlas text-[#6E685C]">
                      {item.export_filename || "—"}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => void handleDelete(item.id)}
                        title="Delete entry"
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
