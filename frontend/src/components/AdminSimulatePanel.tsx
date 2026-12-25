import { useState } from "react";
import { FastForward, Pause, Play, RotateCcw, ShieldCheck, Zap } from "lucide-react";
import { ApiError, api } from "../api";
import type { Scorecard, User } from "../types";

interface AdminSimulatePanelProps {
  matchId: string;
  scorecard: Scorecard;
  user: User | null;
  token: string | null;
  onScorecardUpdate: (sc: Scorecard) => void;
  onOpenAuth: () => void;
}

const OUTCOMES = ["0", "1", "2", "4", "6", "W", "Wd", "Nb"];

export function AdminSimulatePanel({
  matchId,
  scorecard,
  user,
  token,
  onScorecardUpdate,
  onOpenAuth,
}: AdminSimulatePanelProps) {
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [error, setError] = useState("");

  const isAdmin = user?.role === "admin" && Boolean(token);

  const runAction = async (
    payload: { action: "step" | "over" | "reset" | "auto_toggle"; outcome?: string; enabled?: boolean },
    label: string
  ) => {
    if (!token) return;
    setBusy(true);
    setError("");
    setStatusMsg("");
    try {
      const res = await api.simulate(matchId, payload, token);
      if (res.scorecard) onScorecardUpdate(res.scorecard);
      setStatusMsg(label);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Simulation request failed.");
    } finally {
      setBusy(false);
    }
  };

  if (!isAdmin) {
    return (
      <section className="rounded-2xl bg-white p-6 text-center shadow-card">
        <ShieldCheck className="mx-auto h-9 w-9 text-slate-300" aria-hidden="true" />
        <h3 className="mt-2 text-sm font-bold text-slate-900">Admin Controls</h3>
        <p className="mt-1 text-xs text-slate-500">
          Server-enforced admin role is required to trigger deliveries or reset the demo match.
          Fans receive HTTP 403 on <code className="font-mono">POST /api/matches/demo/simulate</code>.
        </p>
        <button
          type="button"
          onClick={onOpenAuth}
          className="mt-4 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white transition hover:bg-slate-800"
        >
          {user ? "Switch to Admin Account" : "Sign in as Admin"}
        </button>
      </section>
    );
  }

  return (
    <section className="space-y-4 rounded-2xl bg-white p-4 shadow-card sm:p-5" aria-label="Admin simulation controls">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-amber-600" aria-hidden="true" />
          <h3 className="text-sm font-bold text-slate-900">Admin Match Simulator</h3>
        </div>
        <button
          type="button"
          disabled={busy}
          onClick={() =>
            void runAction(
              { action: "auto_toggle", enabled: !scorecard.auto_simulate },
              scorecard.auto_simulate ? "Auto-simulator paused." : "Auto-simulator resumed."
            )
          }
          className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold transition ${
            scorecard.auto_simulate
              ? "bg-emerald-100 text-emerald-800 hover:bg-emerald-200"
              : "bg-slate-200 text-slate-700 hover:bg-slate-300"
          }`}
        >
          {scorecard.auto_simulate ? (
            <>
              <Pause className="h-3.5 w-3.5" aria-hidden="true" /> Auto ON
            </>
          ) : (
            <>
              <Play className="h-3.5 w-3.5" aria-hidden="true" /> Auto PAUSED
            </>
          )}
        </button>
      </div>

      {/* Primary Controls */}
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
        <button
          type="button"
          disabled={busy}
          onClick={() => void runAction({ action: "step" }, "Emitted 1 simulated delivery.")}
          className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-pitch-600 py-2.5 text-xs font-semibold text-white transition hover:bg-pitch-700 disabled:opacity-60"
        >
          <Zap className="h-4 w-4" aria-hidden="true" /> Step 1 Ball
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => void runAction({ action: "over" }, "Simulated 6 deliveries.")}
          className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-slate-900 py-2.5 text-xs font-semibold text-white transition hover:bg-slate-800 disabled:opacity-60"
        >
          <FastForward className="h-4 w-4" aria-hidden="true" /> Simulate Over
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => void runAction({ action: "reset" }, "Demo match reset to 0/0.")}
          className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 py-2.5 text-xs font-semibold text-rose-700 transition hover:bg-rose-100 disabled:opacity-60"
        >
          <RotateCcw className="h-4 w-4" aria-hidden="true" /> Reset Demo
        </button>
      </div>

      {/* Deterministic Outcome Buttons */}
      <div>
        <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
          Force Specific Delivery Outcome
        </p>
        <div className="mt-2 grid grid-cols-4 gap-2 sm:grid-cols-8">
          {OUTCOMES.map((o) => (
            <button
              key={o}
              type="button"
              disabled={busy}
              onClick={() =>
                void runAction({ action: "step", outcome: o }, `Emitted forced outcome: ${o}`)
              }
              className={`rounded-xl border py-2 font-mono text-xs font-bold transition disabled:opacity-50 ${
                o === "W"
                  ? "border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100"
                  : o === "6"
                    ? "border-amber-200 bg-amber-50 text-amber-800 hover:bg-amber-100"
                    : o === "4"
                      ? "border-sky-200 bg-sky-50 text-sky-800 hover:bg-sky-100"
                      : "border-slate-200 bg-slate-50 text-slate-800 hover:bg-slate-100"
              }`}
            >
              {o}
            </button>
          ))}
        </div>
      </div>

      {statusMsg && (
        <div role="status" className="rounded-xl bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800">
          {statusMsg}
        </div>
      )}
      {error && (
        <div role="alert" className="rounded-xl bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">
          {error}
        </div>
      )}
    </section>
  );
}
