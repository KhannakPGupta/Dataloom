import { useEffect, useState } from "react";
import {
  Pause,
  Play,
  RotateCcw,
  Square,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
} from "lucide-react";
import type { TaskSessionState } from "../../shared/types";

interface ProgressViewProps {
  task: TaskSessionState;
  activityNote?: string | null;
  busy: boolean;
  onPause: () => Promise<void>;
  onResume: () => Promise<void>;
  onStop: () => Promise<void>;
  onRetryFailed: () => Promise<void>;
}

export function ProgressView({
  task,
  activityNote,
  busy,
  onPause,
  onResume,
  onStop,
  onRetryFailed,
}: ProgressViewProps) {
  const isRunning = task.status === "running";
  const isPaused = task.status === "paused";
  const isCompleted = task.status === "completed";

  const [showDetails, setShowDetails] = useState(false);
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

  // Pick newest collected record for the quiet single-line ticker below
  const latestRecord = task.records[task.records.length - 1];
  const primaryCol = task.schema_def.columns[0];
  const secondaryCol = task.schema_def.columns.find(
    (c, i) => i > 0 && (c.type === "currency" || /price|code|item|sku|time/i.test(c.key))
  );
  const latestTitle =
    latestRecord && primaryCol
      ? String(latestRecord.data[primaryCol.key] || "")
      : "";
  const latestMeta =
    latestRecord && secondaryCol
      ? String(latestRecord.data[secondaryCol.key] || "")
      : "";

  const statusLabel = isCompleted
    ? "Weave complete"
    : isPaused
    ? "Paused"
    : task.status === "stopped"
    ? "Stopped"
    : "Weaving dataset";

  const rightMetaLabel = isCompleted
    ? `Done in ${mins}:${secs}`
    : isRunning
    ? `${mins}:${secs} · ${task.stats.queued_pages} queued`
    : task.stats.queued_pages > 0
    ? `${mins}:${secs} · ${task.stats.queued_pages} queued`
    : `${mins}:${secs}`;

  const recentErrors = task.errors.slice(-8).reverse();

  // Visual silk thread fill for the original 3-strand weaving animation (no misleading % text)
  const totalDiscovered = task.stats.pages_visited + task.stats.queued_pages;
  const visualRatio = isCompleted
    ? 1
    : totalDiscovered > 0
    ? Math.min(0.96, task.stats.pages_visited / totalDiscovered)
    : 0.15;
  const threadMain = Math.max(24, Math.round(visualRatio * 280));
  const threadMid = Math.max(16, Math.round(visualRatio * 268));
  const threadSub = isRunning ? 280 : Math.min(280, Math.max(20, Math.round(visualRatio * 280)));

  return (
    <div className="space-y-3">
      {/* Main Simplified Hero Card */}
      <div className="silk-card p-5 space-y-4">
        <div className="flex items-center justify-between text-xs">
          <span
            className={`inline-flex items-center gap-1.5 font-medium ${
              isCompleted
                ? "text-[#1E5638]"
                : isPaused
                ? "text-[#A64B2A]"
                : "text-[#A64B2A]"
            }`}
          >
            {isCompleted ? (
              <CheckCircle2 className="w-3.5 h-3.5" />
            ) : (
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  isRunning ? "bg-[#A64B2A] animate-pulse" : "bg-[#B89B8B]"
                }`}
              />
            )}
            {statusLabel}
          </span>
          <span className="font-mono-silk text-[11px] text-[#7A6052]">
            {rightMetaLabel}
          </span>
        </div>

        {/* Big Calm Record Count */}
        <div>
          <div className="font-serif-silk text-[44px] leading-none tabular-nums text-[#261C17]">
            {task.stats.records_extracted.toLocaleString()}
          </div>
          <div className="text-xs text-[#7A6052] mt-1.5">
            {isCompleted
              ? task.stats.records_extracted === 1
                ? "record ready for Excel"
                : "records ready for Excel"
              : task.stats.records_extracted === 1
              ? "record collected so far"
              : "records collected so far"}
          </div>
          {isRunning && activityNote && (
            <div
              className="text-[11px] text-[#9A7E6E] mt-1 truncate"
              title={activityNote}
            >
              {activityNote}
            </div>
          )}
        </div>

        {/* Delicate 3-Strand Woven Silk Threads Animation */}
        <svg className="w-full h-7" viewBox="0 0 280 28" fill="none">
          <line x1="0" y1="7" x2="280" y2="7" stroke="#E8D8CA" strokeWidth="2" strokeLinecap="round" />
          <line
            x1="0"
            y1="7"
            x2={threadMain}
            y2="7"
            stroke={isCompleted ? "#2E7D54" : "#A64B2A"}
            strokeWidth="2.5"
            strokeLinecap="round"
            style={{ transition: "all 320ms ease" }}
          />
          <line x1="0" y1="15" x2="280" y2="15" stroke="#E8D8CA" strokeWidth="2" strokeLinecap="round" />
          <line
            x1="0"
            y1="15"
            x2={threadMid}
            y2="15"
            stroke={isCompleted ? "#4B9970" : "#C97954"}
            strokeWidth="2.5"
            strokeLinecap="round"
            style={{ transition: "all 320ms ease" }}
          />
          <line x1="0" y1="23" x2="280" y2="23" stroke="#E8D8CA" strokeWidth="2" strokeLinecap="round" />
          <line
            className={isRunning ? "anim-thread-drift" : ""}
            x1="0"
            y1="23"
            x2={threadSub}
            y2="23"
            stroke={isCompleted ? "#2E7D54" : "#A64B2A"}
            strokeWidth="2"
            strokeLinecap="round"
            style={{ transition: "all 320ms ease" }}
          />
        </svg>

        {/* Quiet Collapsible Technical Details (hidden by default to prevent clutter) */}
        <div className="pt-1 border-t border-[#A64B2A]/10">
          <button
            type="button"
            onClick={() => setShowDetails((v) => !v)}
            className="w-full flex items-center justify-between text-[11px] text-[#856B5C] hover:text-[#261C17] transition"
          >
            <span>
              {task.stats.pages_visited} pages visited · {pagesPerSec} pg/s
              {task.stats.pages_failed > 0 ? ` · ${task.stats.pages_failed} failed` : ""}
            </span>
            <span className="inline-flex items-center gap-0.5">
              Details{" "}
              {showDetails ? (
                <ChevronUp className="w-3 h-3" />
              ) : (
                <ChevronDown className="w-3 h-3" />
              )}
            </span>
          </button>

          {showDetails && (
            <div className="mt-2.5 pt-2.5 border-t border-[#A64B2A]/10 space-y-1.5 text-[11px] text-[#6E5446] font-mono-silk">
              <div className="flex justify-between">
                <span>Skipped / Failed</span>
                <span>
                  {task.stats.pages_skipped} / {task.stats.pages_failed}
                </span>
              </div>
              <div className="flex justify-between">
                <span>Blueprint / AI Calls</span>
                <span>
                  {task.stats.blueprint_active
                    ? `${task.stats.blueprint_hits} local`
                    : "Learning"}{" "}
                  · {task.stats.ai_calls_used} AI
                </span>
              </div>
              <div className="flex justify-between">
                <span>Elapsed Time</span>
                <span>
                  {mins}:{secs}
                </span>
              </div>
              {task.current_url && (
                <div className="truncate text-[10px] text-[#8C7263]" title={task.current_url}>
                  {task.current_url}
                </div>
              )}
              {recentErrors.length > 0 && (
                <div className="pt-2 mt-1 border-t border-[#A64B2A]/10 space-y-1">
                  <div className="text-[10px] font-semibold text-[#922C23] font-sans">
                    Failed Pages ({task.errors.length})
                  </div>
                  <div className="max-h-24 overflow-y-auto space-y-1 pr-0.5">
                    {recentErrors.map((errMsg, idx) => (
                      <div
                        key={idx}
                        className="text-[10px] text-[#922C23] break-all leading-snug"
                      >
                        {errMsg}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Subtle Latest Collected Item Strip */}
      {latestTitle && (
        <div className="silk-card px-3.5 py-2.5 flex items-center justify-between text-xs">
          <span className="truncate text-[#3D2E26]">{latestTitle}</span>
          {latestMeta && (
            <span className="font-semibold shrink-0 ml-3 text-[#A64B2A]">
              {latestMeta}
            </span>
          )}
        </div>
      )}

      {/* Blocker / Pause Notice */}
      {task.notice && !isCompleted && (
        <div className="rounded-2xl bg-[#A64B2A]/10 border border-[#A64B2A]/25 px-3.5 py-2.5 text-xs text-[#6B2D16] flex gap-2 items-start">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-[#A64B2A]" />
          <span>{task.notice}</span>
        </div>
      )}

      {/* Clean Rounded Controls */}
      {(isRunning || isPaused || (task.stats.pages_failed > 0 && !isRunning)) && (
        <div className="flex flex-wrap gap-2">
          {isRunning && (
            <button
              type="button"
              disabled={busy}
              onClick={onPause}
              className="silk-btn-secondary flex-1 inline-flex items-center justify-center gap-1.5 text-xs font-medium py-2.5"
            >
              <Pause className="w-3.5 h-3.5" /> Pause
            </button>
          )}

          {isPaused && (
            <button
              type="button"
              disabled={busy}
              onClick={onResume}
              className="silk-btn flex-1 inline-flex items-center justify-center gap-1.5 text-xs font-semibold py-2.5"
            >
              <Play className="w-3.5 h-3.5" /> Resume
            </button>
          )}

          {(isRunning || isPaused) && (
            <button
              type="button"
              disabled={busy}
              onClick={onStop}
              className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-[14px] bg-[#261C17] hover:bg-[#3A2B23] text-[#FBF7F2] text-xs font-medium py-2.5 transition"
            >
              <Square className="w-3 h-3" /> Stop
            </button>
          )}

          {task.stats.pages_failed > 0 && !isRunning && (
            <button
              type="button"
              disabled={busy}
              onClick={onRetryFailed}
              className="silk-btn-secondary w-full inline-flex items-center justify-center gap-1.5 text-xs font-medium py-2"
            >
              <RotateCcw className="w-3.5 h-3.5" /> Retry Failed ({task.stats.pages_failed})
            </button>
          )}
        </div>
      )}
    </div>
  );
}
