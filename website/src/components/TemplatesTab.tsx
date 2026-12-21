import { useState } from "react";
import { Plus, Trash2, Copy, Check, BookMarked } from "lucide-react";
import { webApi } from "../lib/api";
import type { TemplateRecord } from "../lib/types";

interface TemplatesTabProps {
  templates: TemplateRecord[];
  onRefresh: () => Promise<void>;
}

export function TemplatesTab({ templates, onRefresh }: TemplatesTabProps) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [objective, setObjective] = useState("");
  const [columnsCsv, setColumnsCsv] = useState("");
  const [saving, setSaving] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim() || !objective.trim()) return;
    setSaving(true);
    setError(null);
    try {
      const cols = columnsCsv
        .split(",")
        .map((c) => c.trim())
        .filter(Boolean);
      await webApi.createTemplate({
        name: name.trim(),
        description: description.trim() || undefined,
        objective_template: objective.trim(),
        schema_def: cols.length > 0 ? { columns: cols } : {},
      });
      setName("");
      setDescription("");
      setObjective("");
      setColumnsCsv("");
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save template.");
    } finally {
      setSaving(false);
    }
  }

  async function handleCopy(tpl: TemplateRecord) {
    await navigator.clipboard.writeText(tpl.objective_template);
    setCopiedId(tpl.id);
    setTimeout(() => setCopiedId(null), 1800);
  }

  async function handleDelete(id: string) {
    await webApi.deleteTemplate(id);
    await onRefresh();
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Research Templates</h1>
        <p className="text-sm text-slate-500 mt-1">
          Optional personal shortcuts for instructions you run frequently — never
          mandatory categories.
        </p>
      </div>

      {/* Create Template Form */}
      <form
        onSubmit={handleCreate}
        className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-4"
      >
        <h2 className="text-sm font-bold text-slate-900 uppercase tracking-wide">
          Save a Reusable Template
        </h2>

        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Template Name
            </label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Supplier Technical Specs"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Preferred Columns (Optional, comma-separated)
            </label>
            <input
              type="text"
              value={columnsCsv}
              onChange={(e) => setColumnsCsv(e.target.value)}
              placeholder="Product Name, Code, Material, Price, Source URL"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">
            Natural-Language Research Objective
          </label>
          <textarea
            rows={3}
            required
            value={objective}
            onChange={(e) => setObjective(e.target.value)}
            placeholder="Find all [topic] on this website and collect their..."
            className="w-full rounded-lg border border-slate-300 p-3 text-sm"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">
            Notes (Optional)
          </label>
          <input
            type="text"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Short note on when to reuse this prompt"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        {error && (
          <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
            {error}
          </div>
        )}

        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 px-4 py-2.5 text-sm font-semibold text-white"
        >
          <Plus className="w-4 h-4" />
          {saving ? "Saving..." : "Save Template"}
        </button>
      </form>

      {/* Saved Templates Grid */}
      {templates.length === 0 ? (
        <div className="rounded-2xl bg-white border border-slate-200 p-8 text-center text-sm text-slate-500">
          <BookMarked className="w-8 h-8 text-slate-300 mx-auto mb-2" />
          No templates saved yet.
        </div>
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {templates.map((tpl) => {
            const cols = Array.isArray(tpl.schema_def?.columns)
              ? (tpl.schema_def.columns as string[])
              : [];
            return (
              <div
                key={tpl.id}
                className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-base font-bold text-slate-900">{tpl.name}</div>
                    {tpl.description && (
                      <div className="text-xs text-slate-500">{tpl.description}</div>
                    )}
                  </div>
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => void handleCopy(tpl)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 hover:bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700"
                    >
                      {copiedId === tpl.id ? (
                        <>
                          <Check className="w-3.5 h-3.5 text-emerald-600" /> Copied
                        </>
                      ) : (
                        <>
                          <Copy className="w-3.5 h-3.5" /> Copy Prompt
                        </>
                      )}
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDelete(tpl.id)}
                      className="p-1.5 text-slate-400 hover:text-rose-600"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                <p className="text-xs text-slate-700 bg-slate-50 rounded-lg p-3 border border-slate-100">
                  {tpl.objective_template}
                </p>

                {cols.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {cols.map((c) => (
                      <span
                        key={c}
                        className="text-[11px] bg-indigo-50 text-indigo-700 px-2 py-0.5 rounded-full"
                      >
                        {c}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
