import { Sparkles, Trophy } from "lucide-react";
import type { Scorecard } from "../types";

interface ScoreboardTabProps {
  scorecard: Scorecard;
}

export function ScoreboardTab({ scorecard }: ScoreboardTabProps) {
  return (
    <div className="space-y-4">
      {/* AI Innings Summaries (G2) */}
      {scorecard.innings_summaries.length > 0 && (
        <section aria-label="AI innings highlights" className="rounded-2xl bg-pitch-900 p-4 text-white shadow-card">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-amber-300" aria-hidden="true" />
              <h3 className="text-sm font-bold">
                AI Innings Summary · {scorecard.innings_summaries[0].batting_team}
              </h3>
            </div>
            <span className="font-mono text-xs text-emerald-200 tabular-nums">
              {scorecard.innings_summaries[0].runs}/{scorecard.innings_summaries[0].wickets} (
              {scorecard.innings_summaries[0].overs_display})
            </span>
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-emerald-100/90">
            {scorecard.innings_summaries[0].summary_text}
          </p>
          <ul className="mt-2.5 space-y-1.5">
            {scorecard.innings_summaries[0].highlights.slice(0, 3).map((hl, idx) => (
              <li
                key={idx}
                className="flex items-start gap-2 rounded-lg bg-white/10 px-2.5 py-1.5 text-xs text-emerald-50"
              >
                <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-amber-400 text-[10px] font-bold text-slate-950">
                  {idx + 1}
                </span>
                <span>{hl}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* Batting Table */}
      <section className="overflow-hidden rounded-2xl bg-white shadow-card">
        <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
          <h3 className="text-sm font-bold text-slate-900">
            {scorecard.batting_team} Batting
          </h3>
          <span className="text-xs font-medium text-slate-500">
            Innings {scorecard.current_innings}
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs sm:text-sm">
            <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-2">Batter</th>
                <th className="px-2 py-2 text-right">R</th>
                <th className="px-2 py-2 text-right">B</th>
                <th className="hidden px-2 py-2 text-right sm:table-cell">4s</th>
                <th className="hidden px-2 py-2 text-right sm:table-cell">6s</th>
                <th className="px-4 py-2 text-right">SR</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {scorecard.batters.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-xs text-slate-400">
                    Waiting for the first delivery...
                  </td>
                </tr>
              ) : (
                scorecard.batters.map((b) => (
                  <tr
                    key={b.id}
                    className={b.at_crease ? "bg-pitch-50/50" : undefined}
                  >
                    <td className="px-4 py-2.5">
                      <div className="flex items-center gap-1.5 font-semibold text-slate-900">
                        <span>{b.name}</span>
                        {b.on_strike && (
                          <span
                            className="inline-block h-2 w-2 rounded-full bg-pitch-600"
                            title="On strike"
                            aria-label="On strike"
                          />
                        )}
                      </div>
                      <div className="text-[11px] text-slate-500">{b.dismissal}</div>
                    </td>
                    <td className="px-2 py-2.5 text-right font-mono font-bold text-slate-900 tabular-nums">
                      {b.runs}
                    </td>
                    <td className="px-2 py-2.5 text-right font-mono text-slate-600 tabular-nums">
                      {b.balls}
                    </td>
                    <td className="hidden px-2 py-2.5 text-right font-mono text-slate-600 tabular-nums sm:table-cell">
                      {b.fours}
                    </td>
                    <td className="hidden px-2 py-2.5 text-right font-mono text-slate-600 tabular-nums sm:table-cell">
                      {b.sixes}
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono text-slate-600 tabular-nums">
                      {b.strike_rate.toFixed(1)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 bg-slate-50/70 px-4 py-2.5 text-xs text-slate-600">
          <span>
            Extras: <strong className="font-mono text-slate-900">{scorecard.extras}</strong>{" "}
            <span className="text-slate-500">
              (wd {scorecard.wides}, nb {scorecard.noballs})
            </span>
          </span>
          <span>
            Boundaries:{" "}
            <strong className="font-mono text-slate-900">
              {scorecard.fours}×4 · {scorecard.sixes}×6
            </strong>
          </span>
        </div>
      </section>

      {/* Bowling Table */}
      <section className="overflow-hidden rounded-2xl bg-white shadow-card">
        <div className="border-b border-slate-100 px-4 py-3">
          <h3 className="text-sm font-bold text-slate-900">
            {scorecard.bowling_team} Bowling
          </h3>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs sm:text-sm">
            <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-2">Bowler</th>
                <th className="px-2 py-2 text-right">O</th>
                <th className="px-2 py-2 text-right">R</th>
                <th className="px-2 py-2 text-right">W</th>
                <th className="px-4 py-2 text-right">Econ</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {scorecard.bowlers.map((bw) => (
                <tr key={bw.id} className={bw.is_current ? "bg-pitch-50/50" : undefined}>
                  <td className="px-4 py-2.5 font-semibold text-slate-900">
                    <div className="flex items-center gap-1.5">
                      <span>{bw.name}</span>
                      {bw.is_current && (
                        <span className="rounded bg-pitch-100 px-1.5 py-0.5 text-[10px] font-bold text-pitch-700">
                          Bowling
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="px-2 py-2.5 text-right font-mono text-slate-600 tabular-nums">
                    {bw.overs}
                  </td>
                  <td className="px-2 py-2.5 text-right font-mono text-slate-600 tabular-nums">
                    {bw.runs}
                  </td>
                  <td className="px-2 py-2.5 text-right font-mono font-bold text-slate-900 tabular-nums">
                    {bw.wickets}
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono text-slate-600 tabular-nums">
                    {bw.economy.toFixed(2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Fall of Wickets */}
      {scorecard.fall_of_wickets.length > 0 && (
        <section className="rounded-2xl bg-white p-4 shadow-card">
          <h3 className="text-sm font-bold text-slate-900">Fall of Wickets</h3>
          <div className="mt-2.5 flex flex-wrap gap-2">
            {scorecard.fall_of_wickets.map((fow) => (
              <span
                key={fow.wicket}
                className="rounded-lg bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-800"
              >
                <strong className="font-mono">
                  {fow.score}/{fow.wicket}
                </strong>{" "}
                {fow.player} ({fow.over})
              </span>
            ))}
          </div>
        </section>
      )}

      {/* First Innings Snapshot during Chase */}
      {scorecard.first_innings && (
        <section className="rounded-2xl bg-white p-4 shadow-card">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Trophy className="h-4 w-4 text-pitch-600" aria-hidden="true" />
              <h3 className="text-sm font-bold text-slate-900">
                1st Innings · {scorecard.first_innings.batting_team}
              </h3>
            </div>
            <span className="font-mono text-sm font-bold text-slate-900 tabular-nums">
              {scorecard.first_innings.score}/{scorecard.first_innings.wickets} (
              {scorecard.first_innings.overs_display})
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Run rate {scorecard.first_innings.run_rate.toFixed(2)} · Extras{" "}
            {scorecard.first_innings.extras}
          </p>
        </section>
      )}

      <p className="text-center text-[11px] text-slate-400">
        {scorecard.venue} · {scorecard.format_label} ({scorecard.total_overs} overs/side)
      </p>
    </div>
  );
}
