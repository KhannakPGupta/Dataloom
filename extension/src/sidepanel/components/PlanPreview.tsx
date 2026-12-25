import { useState } from "react";
import { Play, Plus, Trash2, ArrowLeft } from "lucide-react";
import type {
  ColumnSchema,
  ColumnType,
  DatasetSchema,
  TaskSessionState,
} from "../../shared/types";

interface PlanPreviewProps {
  task: TaskSessionState;
  busy: boolean;
  onApproveAndStart: (schema: DatasetSchema) => Promise<void>;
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
    await onApproveAndStart(updatedSchema);
  }

  return (
    <div className="px-4 py-4 space-y-3.5">
      <div className="flex items-center justify-between">
        <button
          type="button"
          onClick={onBack}
          disabled={busy}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#7A6052] hover:text-[#261C17] transition"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Edit prompt
        </button>
        <span className="text-[11px] font-medium px-2.5 py-0.5 rounded-full bg-[#A64B2A]/10 text-[#8E3A1E] capitalize">
          {task.research_plan.strategy.replace("_", " ")}
        </span>
      </div>

      {/* Concise Plan */}
      <div className="silk-card p-3.5 space-y-2.5">
        <h2 className="font-serif-silk text-sm font-medium text-[#261C17]">
          Research Plan
        </h2>
        <ol className="space-y-2 text-xs text-[#4A382E]">
          {task.research_plan.steps.map((step) => (
            <li key={step.step_number} className="flex gap-2.5 items-start">
              <span className="w-4 h-4 rounded-full bg-[#A64B2A]/14 text-[#A64B2A] text-[10px] font-semibold flex items-center justify-center shrink-0 mt-0.5">
                {step.step_number}
              </span>
              <span className="leading-relaxed">{step.description}</span>
            </li>
          ))}
        </ol>
      </div>

      {/* Editable Spreadsheet Columns */}
      <div className="silk-card p-3.5 space-y-3">
        <div className="flex items-baseline justify-between">
          <h2 className="font-serif-silk text-sm font-medium text-[#261C17]">
            Excel Columns ({columns.length})
          </h2>
          <span className="text-[11px] text-[#856B5C]">Editable</span>
        </div>

        <div className="space-y-1.5 max-h-52 overflow-y-auto pr-0.5">
          {columns.map((col, idx) => (
            <div key={`${col.key}-${idx}`} className="flex items-center gap-1.5">
              <input
                type="text"
                value={col.label}
                onChange={(e) => updateColumn(idx, { label: e.target.value })}
                className="silk-input flex-1 min-w-0 px-2.5 py-1.5 text-xs"
              />
              <select
                value={col.type}
                onChange={(e) =>
                  updateColumn(idx, { type: e.target.value as ColumnType })
                }
                className="silk-input px-2 py-1.5 text-[11px] text-[#5C463A]"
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
                className="p-1.5 rounded-lg text-[#9A7E6E] hover:text-[#B84237] disabled:opacity-30 transition"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>

        <div className="flex items-center gap-1.5 pt-2.5 border-t border-[#A64B2A]/12">
          <input
            type="text"
            value={newColLabel}
            onChange={(e) => setNewColLabel(e.target.value)}
            placeholder="Add column…"
            className="silk-input flex-1 min-w-0 px-2.5 py-1.5 text-xs"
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
            className="silk-input px-2 py-1.5 text-[11px] text-[#5C463A]"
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
            className="silk-btn-secondary inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium"
          >
            <Plus className="w-3 h-3" /> Add
          </button>
        </div>
      </div>

      <button
        type="button"
        disabled={busy || columns.length === 0}
        onClick={handleStart}
        className="silk-btn w-full inline-flex items-center justify-center gap-2 text-xs font-semibold py-3"
      >
        <Play className="w-3.5 h-3.5" />
        {busy ? "Starting…" : "Approve & Start Weaving"}
      </button>
    </div>
  );
}
