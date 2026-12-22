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
        className="inline-flex items-center gap-1 font-mono-atlas text-[11px] uppercase text-[#4A4E47] hover:text-[#1F2421]"
      >
        <ArrowLeft className="w-3.5 h-3.5" /> Edit Objective
      </button>

      {/* AI Disclosure Banner */}
      <div
        className={`border px-3 py-2 text-[11px] flex gap-2 items-start ${
          task.ai_disclosure.is_mock_mode
            ? "bg-[#B56E2B]/10 border-[#B56E2B]/40 text-[#5C3612]"
            : "bg-[#264E36]/10 border-[#264E36]/35 text-[#1E3E2B]"
        }`}
      >
        <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
        <div>
          <span className="font-mono-atlas font-bold">
            {task.ai_disclosure.is_mock_mode ? "DEV MOCK MODE" : "GEMINI LIVE"}:
          </span>{" "}
          {task.ai_disclosure.message}
        </div>
      </div>

      {task.notice && (
        <div className="border border-[#264E36]/35 bg-[#264E36]/8 px-3 py-2 text-[11px] text-[#1F2421]">
          {task.notice}
        </div>
      )}

      {/* Research Plan */}
      <div className="ext-card p-3 space-y-2">
        <div className="flex items-center justify-between border-b border-[#E3DCCB] pb-1.5">
          <h2 className="font-mono-atlas text-[11px] font-bold text-[#1F2421] uppercase tracking-wider">
            Research Plan
          </h2>
          <span className="font-mono-atlas text-[10px] font-semibold px-2 py-0.5 bg-[#EFE8D8] border border-[#D4CBB7] text-[#4A4E47] uppercase">
            {task.research_plan.strategy.replace("_", " ")}
          </span>
        </div>
        <ol className="space-y-1.5 text-xs text-[#3B3F39]">
          {task.research_plan.steps.map((step) => (
            <li key={step.step_number} className="flex gap-2">
              <span className="w-4 h-4 bg-[#264E36] text-[#FFFDF8] font-mono-atlas text-[10px] font-bold flex items-center justify-center shrink-0 mt-0.5">
                {step.step_number}
              </span>
              <span>{step.description}</span>
            </li>
          ))}
        </ol>
      </div>

      {/* Editable Columns */}
      <div className="ext-card p-3 space-y-2.5">
        <div>
          <h2 className="font-mono-atlas text-[11px] font-bold text-[#1F2421] uppercase tracking-wider">
            Spreadsheet Columns ({columns.length})
          </h2>
          <p className="text-[11px] text-[#6E685C]">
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
                className="ext-input flex-1 min-w-0 px-2 py-1 text-xs"
              />
              <select
                value={col.type}
                onChange={(e) =>
                  updateColumn(idx, { type: e.target.value as ColumnType })
                }
                className="ext-input px-1.5 py-1 text-[11px] font-mono-atlas"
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
                className="p-1 text-[#6E685C] hover:text-[#9E3329] disabled:opacity-30"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>

        <div className="flex items-center gap-1.5 pt-2 border-t border-[#E3DCCB]">
          <input
            type="text"
            value={newColLabel}
            onChange={(e) => setNewColLabel(e.target.value)}
            placeholder="Add column (e.g. Brand)"
            className="ext-input flex-1 min-w-0 px-2 py-1 text-xs"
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
            className="ext-input px-1.5 py-1 text-[11px] font-mono-atlas"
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
            className="inline-flex items-center gap-1 border border-[#1F2421] bg-[#FAF6EC] hover:bg-[#EFE8D8] px-2 py-1 font-mono-atlas text-[11px] font-semibold text-[#1F2421]"
          >
            <Plus className="w-3 h-3" /> Add
          </button>
        </div>
      </div>

      {/* Browsing Limits */}
      <div className="ext-card p-3 grid grid-cols-2 gap-3">
        <div>
          <label className="block font-mono-atlas text-[10px] uppercase text-[#6E685C] mb-1">
            Max Pages (1–100)
          </label>
          <input
            type="number"
            min={1}
            max={100}
            value={maxPages}
            onChange={(e) => setMaxPages(Number(e.target.value) || 25)}
            className="ext-input w-full px-2 py-1 text-xs font-mono-atlas"
          />
        </div>
        <div>
          <label className="block font-mono-atlas text-[10px] uppercase text-[#6E685C] mb-1">
            Max Time (minutes)
          </label>
          <input
            type="number"
            min={1}
            max={60}
            value={maxMinutes}
            onChange={(e) => setMaxMinutes(Number(e.target.value) || 5)}
            className="ext-input w-full px-2 py-1 text-xs font-mono-atlas"
          />
        </div>
      </div>

      <button
        type="button"
        disabled={busy || columns.length === 0}
        onClick={handleStart}
        className="ext-btn w-full inline-flex items-center justify-center gap-2 font-mono-atlas text-xs font-semibold uppercase py-2.5"
      >
        <Play className="w-3.5 h-3.5" />
        {busy ? "Starting Research..." : "Approve Plan & Start"}
      </button>
    </div>
  );
}
