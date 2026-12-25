import { Sparkles } from "lucide-react";
import type { BallEvent } from "../types";

interface BallFeedTabProps {
  balls: BallEvent[];
}

export function outcomeBadgeStyle(outcome: string): string {
  const o = outcome.toUpperCase();
  if (o === "W") return "bg-rose-600 text-white shadow-sm";
  if (o === "6") return "bg-amber-500 text-slate-950 shadow-sm";
  if (o === "4") return "bg-sky-600 text-white shadow-sm";
  if (o.startsWith("WD") || o.startsWith("NB")) return "bg-orange-100 text-orange-800 border border-orange-200";
  if (o === "0") return "bg-slate-200 text-slate-700";
  return "bg-pitch-100 text-pitch-800";
}

export function BallFeedTab({ balls }: BallFeedTabProps) {
  if (balls.length === 0) {
    return (
      <div className="rounded-2xl bg-white p-8 text-center shadow-card">
        <p className="text-sm font-semibold text-slate-700">No deliveries yet</p>
        <p className="mt-1 text-xs text-slate-500">
          As soon as the bowler runs in, live ball-by-ball updates will appear here.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-2.5" aria-label="Live ball-by-ball commentary feed" aria-live="polite">
      {balls.map((ball) => (
        <article
          key={ball.seq}
          className="animate-ball-in flex items-start gap-3 rounded-2xl bg-white p-3.5 shadow-card"
        >
          <div className="flex shrink-0 flex-col items-center gap-1 pt-0.5">
            <span
              className={`flex h-9 w-9 items-center justify-center rounded-xl font-mono text-xs font-bold tabular-nums ${outcomeBadgeStyle(
                ball.display_outcome
              )}`}
            >
              {ball.display_outcome}
            </span>
            <span className="font-mono text-[11px] font-semibold text-slate-500 tabular-nums">
              {ball.over_display}
            </span>
          </div>

          <div className="min-w-0 flex-1">
            <div className="flex items-center justify-between gap-2">
              <p className="truncate text-xs font-bold text-slate-900 sm:text-sm">
                {ball.bowler} to {ball.striker}
              </p>
              <span className="shrink-0 font-mono text-[10px] text-slate-400 tabular-nums">
                seq #{ball.seq}
              </span>
            </div>

            {ball.commentary ? (
              <p className="mt-1 flex items-start gap-1.5 text-xs leading-relaxed text-slate-600 sm:text-sm">
                <Sparkles
                  className="mt-0.5 h-3.5 w-3.5 shrink-0 text-pitch-600"
                  aria-label="AI commentary"
                />
                <span>{ball.commentary}</span>
              </p>
            ) : (
              <p className="mt-1 text-xs italic text-slate-400">
                Generating commentary...
              </p>
            )}

            {ball.extra_type && (
              <span className="mt-1.5 inline-block rounded-md bg-orange-50 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-orange-700">
                Extra: {ball.extra_type} (+{ball.extra_runs}) · Ball not counted
              </span>
            )}
          </div>
        </article>
      ))}
    </div>
  );
}
