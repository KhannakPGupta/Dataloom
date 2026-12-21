import { useState } from "react";
import { Play, Plus, Trash2, ArrowLeft, ShieldAlert } from "lucide-react";
import type {
  ColumnSchema,
  ColumnType,
  DatasetSchema,
  TaskLimits,
  TaskSessionState,
} from "../../shared/types";

interface PlanPreviewProps {
  task: TaskSessionState;
  busy: boolean;
  onApproveAndStart: (schema: DatasetSchema, limits: TaskLimits) => Promise<void>;
  onBack: () => void;
}

const COLUMN_TYPES: ColumnType[] = [
  "text",
  "number",
  "currency",
  "date",
  "url",
  "list",
  "boolean",
];

function slugify(label: string): string {
  return (
    label
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "") || "column"
  );
}

export function PlanPreview({
  task,
  busy,
  onApproveAndStart,
  onBack,
}: PlanPreviewProps) {
  const [columns, setColumns] = useState<ColumnSchema[]>(task.schema_def.columns);
  const [maxPages, setMaxPages] = useState(task.limits.max_pages);
  const [maxMinutes, setMaxMinutes] = useState(
    Math.max(1, Math.round(task.limits.max_duration_seconds / 60))
  );
  const [newColLabel, setNewColLabel] = useState("");
  const [newColType, setNewColType] = useState<ColumnType>("text");

  function updateColumn(idx: number, patch: Partial<ColumnSchema>) {
    setColumns((prev) =>
      prev.map((col, i) => {
        if (i !== idx) return col;
        const next = { ...col, ...patch };
        if (patch.label !== undefined && col.key !== "source_url") {
          next.key = slugify(patch.label);
        }
        return next;
      })
    );
  }

  function removeColumn(idx: number) {
    setColumns((prev) => prev.filter((_, i) => i !== idx));
  }

  function addColumn() {
    const label = newColLabel.trim();
    if (!label) return;
    setColumns((prev) => [
      ...prev,
      {
        key: slugify(label),
        label,
        type: newColType,
        description: `User-added ${label} column`,
        required: false,
        sheet_name: task.schema_def.primary_sheet,
      },
    ]);
    setNewColLabel("");
    setNewColType("text");
  }

  async function handleStart() {
    const updatedSchema: DatasetSchema = {
      ...task.schema_def,
      columns,
    };
    const updatedLimits: TaskLimits = {
      ...task.limits,
      max_pages: Math.max(1, Math.min(100, maxPages)),
      max_duration_seconds: Math.max(30, maxMinutes * 60),
    };
    await onApproveAndStart(updatedSchema, updatedLimits);
  }

  return (
    <div className="p-3 space-y-3">
      <button
        type="button"
        onClick={onBack}
        disabled={busy}
        className="inline-flex items-center gap-1 text-xs text-slate-600 hover:text-slate-900 font-medium"
      >
        <ArrowLeft className="w-3.5 h-3.5" /> Edit Objective
      </button>

      {/* AI Disclosure Banner */}
      <div
        className={`rounded-lg border px-3 py-2 text-[11px] flex gap-2 items-start ${
          task.ai_disclosure.is_mock_mode
            ? "bg-amber-50 border-amber-200 text-amber-900"
            : "bg-sky-50 border-sky-200 text-sky-900"
        }`}
      >
        <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold">
            {task.ai_disclosure.is_mock_mode ? "DEV MOCK MODE" : "Live Gemini AI"}:
          </span>{" "}
          {task.ai_disclosure.message}
        </div>
      </div>

      {task.notice && (
        <div className="rounded-lg bg-indigo-50 border border-indigo-200 px-3 py-2 text-[11px] text-indigo-900">
          {task.notice}
        </div>
      )}

      {/* Research Plan Preview */}
      <div className="rounded-xl bg-white border border-slate-200 p-3 shadow-xs space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-bold text-slate-900 uppercase tracking-wide">
            Research Plan
          </h2>
          <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">
            {task.research_plan.strategy.replace("_", " ")}
          </span>
        </div>
        <ol className="space-y-1.5 text-xs text-slate-700">
          {task.research_plan.steps.map((step) => (
            <li key={step.step_number} className="flex gap-2">
              <span className="w-4 h-4 rounded-full bg-indigo-100 text-indigo-700 text-[10px] font-bold flex items-center justify-center shrink-0 mt-0.5">
                {step.step_number}
              </span>
              <span>{step.description}</span>
            </li>
          ))}
        </ol>
      </div>

      {/* Editable Dynamic Spreadsheet Columns */}
      <div className="rounded-xl bg-white border border-slate-200 p-3 shadow-xs space-y-2.5">
        <div>
          <h2 className="text-xs font-bold text-slate-900 uppercase tracking-wide">
            Spreadsheet Columns ({columns.length})
          </h2>
          <p className="text-[11px] text-slate-500">
            Rename, change types, add, or remove columns before running.
          </p>
        </div>

        <div className="space-y-1.5 max-h-56 overflow-y-auto pr-1">
          {columns.map((col, idx) => (
            <div key={`${col.key}-${idx}`} className="flex items-center gap-1.5">
              <input
                type="text"
                value={col.label}
                onChange={(e) => updateColumn(idx, { label: e.target.value })}
                className="flex-1 min-w-0 rounded-md border border-slate-300 px-2 py-1 text-xs focus:outline-none focus:ring-1 focus:ring-indigo-500"
              />
              <select
                value={col.type}
                onChange={(e) =>
                  updateColumn(idx, { type: e.target.value as ColumnType })
                }
                className="rounded-md border border-slate-300 px-1.5 py-1 text-[11px] bg-white"
              >
                {COLUMN_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => removeColumn(idx)}
                disabled={columns.length <= 1}
                title="Remove column"
                className="p-1 text-slate-400 hover:text-rose-600 disabled:opacity-30"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>

        <div className="flex items-center gap-1.5 pt-2 border-t border-slate-100">
          <input
            type="text"
            value={newColLabel}
            onChange={(e) => setNewColLabel(e.target.value)}
            placeholder="Add column (e.g. Brand)"
            className="flex-1 min-w-0 rounded-md border border-slate-300 px-2 py-1 text-xs"
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                addColumn();
              }
            }}
          />
          <select
            value={newColType}
            onChange={(e) => setNewColType(e.target.value as ColumnType)}
            className="rounded-md border border-slate-300 px-1.5 py-1 text-[11px] bg-white"
          >
            {COLUMN_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={addColumn}
            className="inline-flex items-center gap-1 rounded-md bg-slate-100 hover:bg-slate-200 px-2 py-1 text-xs font-medium text-slate-700"
          >
            <Plus className="w-3.5 h-3.5" /> Add
          </button>
        </div>
      </div>

      {/* Browsing Limits */}
      <div className="rounded-xl bg-white border border-slate-200 p-3 shadow-xs grid grid-cols-2 gap-3">
        <div>
          <label className="block text-[11px] font-medium text-slate-600 mb-1">
            Max Pages (1–100)
          </label>
          <input
            type="number"
            min={1}
            max={100}
            value={maxPages}
            onChange={(e) => setMaxPages(Number(e.target.value) || 25)}
            className="w-full rounded-md border border-slate-300 px-2 py-1 text-xs"
          />
        </div>
        <div>
          <label className="block text-[11px] font-medium text-slate-600 mb-1">
            Max Time (minutes)
          </label>
          <input
            type="number"
            min={1}
            max={60}
            value={maxMinutes}
            onChange={(e) => setMaxMinutes(Number(e.target.value) || 5)}
            className="w-full rounded-md border border-slate-300 px-2 py-1 text-xs"
          />
        </div>
      </div>

      <button
        type="button"
        disabled={busy || columns.length === 0}
        onClick={handleStart}
        className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-semibold py-2.5 shadow-xs transition"
      >
        <Play className="w-4 h-4" />
        {busy ? "Starting Research..." : "Approve Plan & Start Research"}
      </button>
    </div>
  );
}
