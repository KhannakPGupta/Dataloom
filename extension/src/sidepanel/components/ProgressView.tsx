import { Pause, Play, RotateCcw, Square, AlertTriangle, CheckCircle2 } from "lucide-react";
import type { TaskSessionState } from "../../shared/types";

interface ProgressViewProps {
  task: TaskSessionState;
  busy: boolean;
  onPause: () => Promise<void>;
  onResume: () => Promise<void>;
  onStop: () => Promise<void>;
  onRetryFailed: () => Promise<void>;
}

const STATUS_BADGE: Record<string, string> = {
  running: "bg-indigo-100 text-indigo-800",
  paused: "bg-amber-100 text-amber-800",
  completed: "bg-emerald-100 text-emerald-800",
  stopped: "bg-slate-200 text-slate-800",
  failed: "bg-rose-100 text-rose-800",
};

export function ProgressView({
  task,
  busy,
  onPause,
  onResume,
  onStop,
  onRetryFailed,
}: ProgressViewProps) {
  const isRunning = task.status === "running";
  const isPaused = task.status === "paused";
  const isFinished = task.status === "completed" || task.status === "stopped";

  return (
    <div className="rounded-xl bg-white border border-slate-200 p-3 shadow-xs space-y-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="text-[11px] font-medium text-slate-500">{task.domain}</div>
          <div className="text-xs font-semibold text-slate-900 line-clamp-2">
            {task.objective}
          </div>
        </div>
        <span
          className={`shrink-0 text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${
            STATUS_BADGE[task.status] || "bg-slate-100 text-slate-700"
          }`}
        >
          {task.status}
        </span>
      </div>

      {/* Current Page URL */}
      {task.current_url && (
        <div className="rounded-md bg-slate-50 border border-slate-200 px-2.5 py-1.5 text-[11px] text-slate-600 truncate">
          <span className="font-semibold text-slate-700">Page:</span> {task.current_url}
        </div>
      )}

      {/* Live Metrics Grid */}
      <div className="grid grid-cols-5 gap-1.5 text-center">
        <MetricBox label="Visited" value={task.stats.pages_visited} />
        <MetricBox label="Relevant" value={task.stats.relevant_found} />
        <MetricBox label="Records" value={task.stats.records_extracted} accent />
        <MetricBox label="Skipped" value={task.stats.pages_skipped} />
        <MetricBox label="Failed" value={task.stats.pages_failed} warn={task.stats.pages_failed > 0} />
      </div>

      {/* Notices / Limits / Blockers */}
      {task.notice && (
        <div
          className={`rounded-lg px-2.5 py-2 text-[11px] flex gap-2 items-start border ${
            task.stats.limit_reached || isPaused
              ? "bg-amber-50 border-amber-200 text-amber-900"
              : "bg-emerald-50 border-emerald-200 text-emerald-900"
          }`}
        >
          {isFinished && !task.stats.limit_reached ? (
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
          ) : (
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
          )}
          <span>{task.notice}</span>
        </div>
      )}

      {task.errors.length > 0 && (
        <div className="rounded-lg bg-rose-50 border border-rose-200 p-2 text-[11px] text-rose-800 space-y-1 max-h-24 overflow-y-auto">
          <div className="font-semibold">Errors & Limitations ({task.errors.length})</div>
          {task.errors.slice(-3).map((err, i) => (
            <div key={i} className="truncate" title={err}>
              • {err}
            </div>
          ))}
        </div>
      )}

      {/* User Controls */}
      <div className="flex flex-wrap gap-1.5 pt-1">
        {isRunning && (
          <button
            type="button"
            disabled={busy}
            onClick={onPause}
            className="flex-1 inline-flex items-center justify-center gap-1 rounded-lg bg-amber-500 hover:bg-amber-600 text-white text-xs font-semibold py-2"
          >
            <Pause className="w-3.5 h-3.5" /> Pause
          </button>
        )}

        {isPaused && (
          <button
            type="button"
            disabled={busy}
            onClick={onResume}
            className="flex-1 inline-flex items-center justify-center gap-1 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold py-2"
          >
            <Play className="w-3.5 h-3.5" /> Resume
          </button>
        )}

        {(isRunning || isPaused) && (
          <button
            type="button"
            disabled={busy}
            onClick={onStop}
            className="flex-1 inline-flex items-center justify-center gap-1 rounded-lg bg-slate-800 hover:bg-slate-900 text-white text-xs font-semibold py-2"
          >
            <Square className="w-3.5 h-3.5" /> Stop
          </button>
        )}

        {task.stats.pages_failed > 0 && !isRunning && (
          <button
            type="button"
            disabled={busy}
            onClick={onRetryFailed}
            className="w-full inline-flex items-center justify-center gap-1 rounded-lg border border-indigo-300 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 text-xs font-semibold py-1.5"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Retry Failed Pages ({task.stats.pages_failed})
          </button>
        )}
      </div>
    </div>
  );
}

function MetricBox({
  label,
  value,
  accent,
  warn,
}: {
  label: string;
  value: number;
  accent?: boolean;
  warn?: boolean;
}) {
  return (
    <div
      className={`rounded-lg py-1.5 px-1 border ${
        accent
          ? "bg-indigo-50 border-indigo-200 text-indigo-900"
          : warn
          ? "bg-rose-50 border-rose-200 text-rose-800"
          : "bg-slate-50 border-slate-200 text-slate-800"
      }`}
    >
      <div className="text-sm font-bold leading-tight">{value}</div>
      <div className="text-[10px] text-slate-500">{label}</div>
    </div>
  );
}
