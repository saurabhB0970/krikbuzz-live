import { Medal, Trophy } from "lucide-react";
import type { LeaderboardEntry } from "../types";

interface LeaderboardTabProps {
  entries: LeaderboardEntry[];
  currentUserId?: number;
}

export function LeaderboardTab({ entries, currentUserId }: LeaderboardTabProps) {
  if (entries.length === 0) {
    return (
      <div className="rounded-2xl bg-white p-8 text-center shadow-card">
        <Trophy className="mx-auto h-8 w-8 text-slate-300" aria-hidden="true" />
        <p className="mt-2 text-sm font-semibold text-slate-700">No scored predictions yet</p>
        <p className="mt-1 text-xs text-slate-500">
          Predict an upcoming over in the Predict tab — points appear live once the over finishes!
        </p>
      </div>
    );
  }

  return (
    <section className="overflow-hidden rounded-2xl bg-white shadow-card" aria-label="Fan prediction leaderboard">
      <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
        <div className="flex items-center gap-2">
          <Trophy className="h-4 w-4 text-amber-500" aria-hidden="true" />
          <h3 className="text-sm font-bold text-slate-900">Live Fan Leaderboard</h3>
        </div>
        <span className="text-[11px] font-medium text-slate-500">
          {entries.length} ranked
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs sm:text-sm">
          <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2">Rank</th>
              <th className="px-2 py-2">Fan</th>
              <th className="px-2 py-2 text-right">Exact</th>
              <th className="px-2 py-2 text-right">Near</th>
              <th className="px-4 py-2 text-right">Pts</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {entries.map((entry) => {
              const isMe = currentUserId === entry.user_id;
              return (
                <tr key={entry.user_id} className={isMe ? "bg-pitch-50" : undefined}>
                  <td className="px-4 py-3 font-mono font-bold tabular-nums">
                    {entry.rank <= 3 ? (
                      <span
                        className={`inline-flex h-6 w-6 items-center justify-center rounded-full text-xs ${
                          entry.rank === 1
                            ? "bg-amber-400 text-slate-950"
                            : entry.rank === 2
                              ? "bg-slate-200 text-slate-800"
                              : "bg-orange-200 text-orange-900"
                        }`}
                      >
                        <Medal className="h-3.5 w-3.5" aria-hidden="true" />
                      </span>
                    ) : (
                      <span className="text-slate-500">#{entry.rank}</span>
                    )}
                  </td>
                  <td className="px-2 py-3 font-semibold text-slate-900">
                    {entry.name}
                    {isMe && (
                      <span className="ml-1.5 rounded bg-pitch-600 px-1.5 py-0.5 text-[10px] font-bold text-white">
                        You
                      </span>
                    )}
                  </td>
                  <td className="px-2 py-3 text-right font-mono text-emerald-700 tabular-nums">
                    {entry.exact_hits}
                  </td>
                  <td className="px-2 py-3 text-right font-mono text-amber-700 tabular-nums">
                    {entry.near_hits}
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-base font-extrabold text-slate-900 tabular-nums">
                    {entry.points}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
