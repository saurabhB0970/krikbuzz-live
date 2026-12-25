import { useState } from "react";
import { CheckCircle2, Lock, Target } from "lucide-react";
import { ApiError, api } from "../api";
import type { PredictionBucket, PredictionItem, Scorecard, User } from "../types";

interface PredictionsTabProps {
  matchId: string;
  scorecard: Scorecard;
  user: User | null;
  token: string | null;
  distribution: Record<PredictionBucket, number>;
  predictions: PredictionItem[];
  onRefresh: () => Promise<void>;
  onOpenAuth: () => void;
}

const BUCKETS: Array<{ value: PredictionBucket; label: string; hint: string }> = [
  { value: "0-5", label: "0–5 Runs", hint: "Tight over / wicket" },
  { value: "6-10", label: "6–10 Runs", hint: "Balanced over" },
  { value: "11+", label: "11+ Runs", hint: "Big hitting over" },
];

export function PredictionsTab({
  matchId,
  scorecard,
  user,
  token,
  distribution,
  predictions,
  onRefresh,
  onOpenAuth,
}: PredictionsTabProps) {
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const nextOver = scorecard.next_open_over;
  const existingForNext = nextOver
    ? predictions.find((p) => p.innings === scorecard.current_innings && p.over === nextOver)
    : undefined;

  const totalVotes = Math.max(
    1,
    (distribution["0-5"] || 0) + (distribution["6-10"] || 0) + (distribution["11+"] || 0)
  );

  const handlePredict = async (bucket: PredictionBucket) => {
    setError("");
    setSuccess("");
    if (!user || !token) {
      onOpenAuth();
      return;
    }
    if (!nextOver) return;

    setSubmitting(true);
    try {
      await api.submitPrediction(
        matchId,
        { innings: scorecard.current_innings, over: nextOver, bucket },
        token
      );
      setSuccess(`Locked in ${bucket} runs for Innings ${scorecard.current_innings}, Over ${nextOver}!`);
      await onRefresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save prediction.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Main Picker Card */}
      <section className="rounded-2xl bg-white p-4 shadow-card sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <div className="flex items-center gap-2">
              <Target className="h-4 w-4 text-pitch-600" aria-hidden="true" />
              <h3 className="text-sm font-bold text-slate-900">
                {nextOver
                  ? `Predict Over ${nextOver} (Innings ${scorecard.current_innings})`
                  : "All Overs Locked"}
              </h3>
            </div>
            <p className="mt-0.5 text-xs text-slate-500">
              Locks automatically on the first delivery of the over.
            </p>
          </div>

          <span className="rounded-full bg-pitch-50 px-2.5 py-1 text-[11px] font-semibold text-pitch-700">
            Exact +10 · Adjacent +3
          </span>
        </div>

        {!nextOver ? (
          <div className="mt-4 flex items-center gap-2 rounded-xl bg-slate-100 px-3.5 py-3 text-xs font-medium text-slate-600">
            <Lock className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>No open over remains in this innings. Wait for the next innings or loop!</span>
          </div>
        ) : existingForNext ? (
          <div className="mt-4 flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-3 text-xs font-semibold text-emerald-800">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" aria-hidden="true" />
            <span>
              Your pick for Over {nextOver} is locked: <strong>{existingForNext.bucket} runs</strong>.
              Results settle when Over {nextOver} finishes.
            </span>
          </div>
        ) : (
          <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-3">
            {BUCKETS.map((b) => (
              <button
                key={b.value}
                type="button"
                disabled={submitting}
                onClick={() => handlePredict(b.value)}
                className="group rounded-xl border-2 border-slate-200 bg-slate-50 p-3.5 text-left transition hover:border-pitch-600 hover:bg-pitch-50 focus:outline-none focus:ring-2 focus:ring-pitch-500 disabled:opacity-60"
              >
                <div className="font-mono text-base font-extrabold text-slate-900 group-hover:text-pitch-700">
                  {b.label}
                </div>
                <div className="mt-0.5 text-[11px] text-slate-500">{b.hint}</div>
              </button>
            ))}
          </div>
        )}

        {!user && nextOver && (
          <p className="mt-3 text-xs text-slate-500">
            <button
              type="button"
              onClick={onOpenAuth}
              className="font-semibold text-pitch-700 underline underline-offset-2"
            >
              Sign in as a fan
            </button>{" "}
            to submit your prediction and earn leaderboard points.
          </p>
        )}

        {error && (
          <div role="alert" className="mt-3 rounded-xl bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">
            {error}
          </div>
        )}
        {success && (
          <div role="status" className="mt-3 rounded-xl bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800">
            {success}
          </div>
        )}

        {/* Fan Crowd Distribution */}
        {nextOver && (
          <div className="mt-5 border-t border-slate-100 pt-4">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              Crowd Picks for Over {nextOver}
            </p>
            <div className="mt-2.5 space-y-2">
              {BUCKETS.map((b) => {
                const count = distribution[b.value] || 0;
                const pct = Math.round((count / totalVotes) * 100);
                return (
                  <div key={b.value} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="font-mono font-semibold text-slate-700">{b.value}</span>
                      <span className="font-mono text-slate-500 tabular-nums">
                        {count} pick{count === 1 ? "" : "s"}
                      </span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full bg-pitch-600 transition-all duration-300"
                        style={{ width: `${count > 0 ? Math.max(pct, 6) : 0}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </section>

      {/* My Prediction History */}
      <section className="rounded-2xl bg-white p-4 shadow-card">
        <h3 className="text-sm font-bold text-slate-900">Your Predictions</h3>
        {!user ? (
          <p className="mt-2 text-xs text-slate-500">Sign in to track your prediction history.</p>
        ) : predictions.length === 0 ? (
          <p className="mt-2 text-xs text-slate-500">
            You haven&apos;t made any predictions in this match yet.
          </p>
        ) : (
          <div className="mt-3 space-y-2">
            {predictions.map((p) => (
              <div
                key={p.id}
                className="flex items-center justify-between gap-2 rounded-xl border border-slate-100 bg-slate-50/70 px-3 py-2.5 text-xs"
              >
                <div>
                  <span className="font-bold text-slate-900">
                    Inn {p.innings} · Over {p.over}
                  </span>
                  <span className="ml-2 font-mono font-semibold text-slate-700">
                    Pick: {p.bucket}
                  </span>
                  {p.actual_runs !== null && (
                    <span className="ml-2 text-slate-500">
                      (Actual: {p.actual_runs} · {p.actual_bucket})
                    </span>
                  )}
                </div>
                <span
                  className={`rounded-full px-2 py-0.5 font-mono text-[11px] font-bold tabular-nums ${
                    p.outcome === "exact"
                      ? "bg-emerald-100 text-emerald-800"
                      : p.outcome === "near"
                        ? "bg-amber-100 text-amber-800"
                        : p.outcome === "miss"
                          ? "bg-rose-100 text-rose-800"
                          : "bg-slate-200 text-slate-600"
                  }`}
                >
                  {p.outcome === "pending"
                    ? "Pending"
                    : `+${p.points ?? 0} ${p.outcome}`}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
