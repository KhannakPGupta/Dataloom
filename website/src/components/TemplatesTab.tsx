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
    <div className="space-y-6 pb-2">
      <div className="border-b-2 border-[#1F2421] pb-4">
        <h1 className="font-folio text-3xl font-bold text-[#1F2421]">Templates</h1>
        <p className="text-sm text-[#4A4E47] mt-1">
          Optional personal shortcuts for research instructions you reuse often — never
          mandatory categories.
        </p>
      </div>

      {/* Create Template Form */}
      <form
        onSubmit={handleCreate}
        className="border border-[#1F2421] bg-[#FAF6EC] p-5 space-y-4"
      >
        <div className="font-mono-atlas text-xs font-bold uppercase tracking-wider text-[#264E36]">
          Save Reusable Template
        </div>

        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="block font-mono-atlas text-[11px] uppercase text-[#4A4E47] mb-1">
              Template Name
            </label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Supplier Technical Specs"
              className="atlas-input w-full px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block font-mono-atlas text-[11px] uppercase text-[#4A4E47] mb-1">
              Preferred Columns (Optional, comma-separated)
            </label>
            <input
              type="text"
              value={columnsCsv}
              onChange={(e) => setColumnsCsv(e.target.value)}
              placeholder="Product Name, Code, Material, Price, Source URL"
              className="atlas-input w-full px-3 py-2 text-sm"
            />
          </div>
        </div>

        <div>
          <label className="block font-mono-atlas text-[11px] uppercase text-[#4A4E47] mb-1">
            Natural-Language Objective
          </label>
          <textarea
            rows={3}
            required
            value={objective}
            onChange={(e) => setObjective(e.target.value)}
            placeholder="Find all [topic] on this website and collect their..."
            className="atlas-input w-full p-3 text-sm"
          />
        </div>

        <div className="grid sm:grid-cols-12 gap-4 items-end">
          <div className="sm:col-span-9">
            <label className="block font-mono-atlas text-[11px] uppercase text-[#4A4E47] mb-1">
              Notes (Optional)
            </label>
            <input
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Short note on when to reuse this template"
              className="atlas-input w-full px-3 py-2 text-sm"
            />
          </div>
          <div className="sm:col-span-3">
            <button
              type="submit"
              disabled={saving}
              className="atlas-btn w-full inline-flex items-center justify-center gap-1.5 px-4 py-2.5 font-mono-atlas text-xs font-semibold uppercase"
            >
              <Plus className="w-4 h-4" />
              {saving ? "Saving..." : "Save Template"}
            </button>
          </div>
        </div>

        {error && (
          <div className="border border-[#9E3329]/40 bg-[#9E3329]/8 px-3 py-2 text-xs text-[#9E3329]">
            {error}
          </div>
        )}
      </form>

      {/* Saved Templates Grid */}
      {templates.length === 0 ? (
        <div className="folio-inset p-8 text-center text-sm text-[#6E685C]">
          <BookMarked className="w-7 h-7 text-[#9C9484] mx-auto mb-2" />
          No templates saved yet.
        </div>
      ) : (
        <div className="grid md:grid-cols-2 gap-4 items-stretch">
          {templates.map((tpl) => {
            const cols = Array.isArray(tpl.schema_def?.columns)
              ? (tpl.schema_def.columns as string[])
              : [];
            return (
              <div
                key={tpl.id}
                className="folio-card p-5 flex flex-col justify-between gap-3 shadow-[3px_3px_0px_#E5DEC9]"
              >
                <div className="space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="font-folio text-lg font-bold text-[#1F2421]">
                        {tpl.name}
                      </div>
                      {tpl.description && (
                        <div className="text-xs text-[#6E685C]">{tpl.description}</div>
                      )}
                    </div>
                    <div className="flex items-center gap-1 shrink-0">
                      <button
                        type="button"
                        onClick={() => void handleCopy(tpl)}
                        className="atlas-outline-btn inline-flex items-center gap-1 px-2.5 py-1 font-mono-atlas text-[11px]"
                      >
                        {copiedId === tpl.id ? (
                          <>
                            <Check className="w-3 h-3 text-[#264E36]" /> Copied
                          </>
                        ) : (
                          <>
                            <Copy className="w-3 h-3" /> Copy
                          </>
                        )}
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDelete(tpl.id)}
                        className="p-1.5 text-[#6E685C] hover:text-[#9E3329]"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>

                  <p className="font-folio italic text-xs text-[#1F2421] bg-[#F6F1E6] p-3 border border-[#DDD5C3] leading-relaxed">
                    {tpl.objective_template}
                  </p>
                </div>

                {cols.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 font-mono-atlas text-[11px]">
                    {cols.map((c) => (
                      <span
                        key={c}
                        className="bg-[#264E36]/10 text-[#264E36] border border-[#264E36]/20 px-2 py-0.5"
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
