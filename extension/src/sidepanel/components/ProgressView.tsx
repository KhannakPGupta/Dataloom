import { useEffect, useState } from "react";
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
  running: "bg-[#264E36] text-[#FFFDF8]",
  paused: "bg-[#B56E2B] text-[#FFFDF8]",
  completed: "bg-[#264E36]/15 text-[#264E36] border border-[#264E36]/30",
  stopped: "bg-[#EFE8D8] text-[#4A4E47] border border-[#C8BFA8]",
  failed: "bg-[#9E3329]/15 text-[#9E3329] border border-[#9E3329]/30",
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

  const [nowMs, setNowMs] = useState(() => Date.now());
  useEffect(() => {
    if (!isRunning) return;
    const timer = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [isRunning]);

  const startMs = task.started_at ? Date.parse(task.started_at) : nowMs;
  const endMs = task.completed_at ? Date.parse(task.completed_at) : nowMs;
  const elapsedSec = Math.max(1, Math.round((endMs - startMs) / 1000));
  const pagesPerSec = (task.stats.pages_visited / elapsedSec).toFixed(1);
  const mins = Math.floor(elapsedSec / 60);
  const secs = String(elapsedSec % 60).padStart(2, "0");

  const totalDiscovered = task.stats.pages_visited + task.stats.queued_pages;
  const progressPct =
    task.status === "completed"
      ? 100
      : totalDiscovered > 0
      ? Math.min(99, Math.round((task.stats.pages_visited / totalDiscovered) * 100))
      : 0;

  return (
    <div className="ext-card p-3 space-y-3">
      {task.status === "completed" && (
        <div className="bg-[#264E36] text-[#FFFDF8] px-3 py-2 flex items-center gap-2 font-mono-atlas text-xs font-semibold">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>
            SCAN COMPLETE — {task.stats.records_extracted.toLocaleString()} record(s) ready to download!
          </span>
        </div>
      )}

      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="font-mono-atlas text-[11px] font-semibold text-[#264E36]">
            {task.domain}
          </div>
          <div className="text-xs font-semibold text-[#1F2421] line-clamp-2">
            {task.objective}
          </div>
        </div>
        <span
          className={`shrink-0 font-mono-atlas text-[10px] font-bold uppercase px-2 py-0.5 ${
            STATUS_BADGE[task.status] || "bg-[#EFE8D8] text-[#4A4E47]"
          }`}
        >
          {task.status}
        </span>
      </div>

      {task.current_url && (
        <div className="bg-[#F6F1E6] border border-[#D4CBB7] px-2.5 py-1.5 font-mono-atlas text-[11px] text-[#4A4E47] truncate">
          <span className="font-bold text-[#1F2421]">URL:</span> {task.current_url}
        </div>
      )}

      <div className="grid grid-cols-5 gap-1.5 text-center">
        <MetricBox label="Visited" value={task.stats.pages_visited} />
        <MetricBox label="Relevant" value={task.stats.relevant_found} />
        <MetricBox label="Records" value={task.stats.records_extracted} accent />
        <MetricBox label="Skipped" value={task.stats.pages_skipped} />
        <MetricBox
          label="Failed"
          value={task.stats.pages_failed}
          warn={task.stats.pages_failed > 0}
        />
      </div>

      {/* Live Progress Bar (Visited vs Total Discovered) */}
      <div className="space-y-1">
        <div className="flex items-center justify-between font-mono-atlas text-[10px] text-[#6E685C]">
          <span>
            {task.status === "completed"
              ? "All discovered pages finished"
              : `Progress (${task.stats.pages_visited} / ${Math.max(totalDiscovered, 1)} discovered)`}
          </span>
          <span className="font-bold text-[#1F2421]">{progressPct}%</span>
        </div>
        <div className="w-full h-2 bg-[#E3DCCB] overflow-hidden border border-[#C8BFA8]">
          <div
            className="h-full bg-[#264E36] transition-all duration-300"
            style={{ width: `${progressPct}%` }}
          />
        </div>
      </div>

      {/* Hybrid Blueprint & AI Efficiency Bar */}
      <div className="bg-[#FAF6EC] border border-[#D4CBB7] px-2.5 py-1.5 font-mono-atlas text-[10px] text-[#4A4E47] space-y-1">
        <div className="flex items-center justify-between">
          <span>
            Blueprint:{" "}
            <strong className={task.stats.blueprint_active ? "text-[#264E36]" : "text-[#6E685C]"}>
              {task.stats.blueprint_active
                ? `Active (${task.stats.blueprint_hits} local)`
                : "Learning..."}
            </strong>
          </span>
          <span>
            AI Calls: <strong className="text-[#1F2421]">{task.stats.ai_calls_used}</strong>
          </span>
        </div>
        <div className="flex items-center justify-between text-[#6E685C] border-t border-[#E3DCCB] pt-1">
          <span>
            Speed: <strong className="text-[#1F2421]">{pagesPerSec} pg/s</strong> · Time:{" "}
            <strong className="text-[#1F2421]">
              {mins}:{secs}
            </strong>
          </span>
          <span>
            Queued: <strong className="text-[#1F2421]">{task.stats.queued_pages}</strong>
          </span>
        </div>
      </div>

      {task.notice && (
        <div
          className={`px-2.5 py-2 text-[11px] flex gap-2 items-start border ${
            task.stats.limit_reached || isPaused
              ? "bg-[#B56E2B]/10 border-[#B56E2B]/35 text-[#5C3612]"
              : "bg-[#264E36]/10 border-[#264E36]/30 text-[#1E3E2B]"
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
        <div className="bg-[#9E3329]/8 border border-[#9E3329]/30 p-2 text-[11px] text-[#9E3329] space-y-1 max-h-24 overflow-y-auto">
          <div className="font-mono-atlas font-bold">
            Errors &amp; Limitations ({task.errors.length})
          </div>
          {task.errors.slice(-3).map((err, i) => (
            <div key={i} className="truncate" title={err}>
              • {err}
            </div>
          ))}
        </div>
      )}

      <div className="flex flex-wrap gap-1.5 pt-1 font-mono-atlas">
        {isRunning && (
          <button
            type="button"
            disabled={busy}
            onClick={onPause}
            className="flex-1 inline-flex items-center justify-center gap-1 bg-[#B56E2B] hover:bg-[#935720] text-[#FFFDF8] text-xs font-semibold py-2 uppercase"
          >
            <Pause className="w-3.5 h-3.5" /> Pause
          </button>
        )}

        {isPaused && (
          <button
            type="button"
            disabled={busy}
            onClick={onResume}
            className="ext-btn flex-1 inline-flex items-center justify-center gap-1 text-xs font-semibold py-2 uppercase"
          >
            <Play className="w-3.5 h-3.5" /> Resume
          </button>
        )}

        {(isRunning || isPaused) && (
          <button
            type="button"
            disabled={busy}
            onClick={onStop}
            className="flex-1 inline-flex items-center justify-center gap-1 bg-[#1F2421] hover:bg-[#3B3F39] text-[#FFFDF8] text-xs font-semibold py-2 uppercase"
          >
            <Square className="w-3.5 h-3.5" /> Stop
          </button>
        )}

        {task.stats.pages_failed > 0 && !isRunning && (
          <button
            type="button"
            disabled={busy}
            onClick={onRetryFailed}
            className="w-full inline-flex items-center justify-center gap-1 border border-[#264E36] bg-[#264E36]/10 hover:bg-[#264E36]/20 text-[#264E36] text-xs font-semibold py-1.5 uppercase"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Retry Failed ({task.stats.pages_failed})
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
      className={`py-1.5 px-1 border ${
        accent
          ? "bg-[#264E36]/10 border-[#264E36]/35 text-[#264E36]"
          : warn
          ? "bg-[#9E3329]/10 border-[#9E3329]/35 text-[#9E3329]"
          : "bg-[#FAF6EC] border-[#D4CBB7] text-[#1F2421]"
      }`}
    >
      <div className="font-folio text-sm font-bold leading-tight">{value}</div>
      <div className="font-mono-atlas text-[9px] uppercase text-[#6E685C]">{label}</div>
    </div>
  );
}
