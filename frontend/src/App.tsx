import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  BarChart3,
  MessageSquare,
  ShieldCheck,
  Sparkles,
  Target,
  Trophy,
} from "lucide-react";
import { ApiError, api } from "./api";
import { AdminSimulatePanel } from "./components/AdminSimulatePanel";
import { AskMatchTab } from "./components/AskMatchTab";
import { AuthModal } from "./components/AuthModal";
import { BallFeedTab, outcomeBadgeStyle } from "./components/BallFeedTab";
import { FanChatTab } from "./components/FanChatTab";
import { Header } from "./components/Header";
import { LeaderboardTab } from "./components/LeaderboardTab";
import { PredictionsTab } from "./components/PredictionsTab";
import { ScoreboardTab } from "./components/ScoreboardTab";
import { ScoreboardSkeleton } from "./components/Skeleton";
import { useAuth } from "./hooks/useAuth";
import { useWicketNotifications } from "./hooks/useNotifications";
import type {
  BallEvent,
  ChatMsg,
  LeaderboardEntry,
  PredictionBucket,
  PredictionItem,
  Scorecard,
  TabId,
  WsStatus,
} from "./types";
import { MatchSocketClient, type WsInboundEvent } from "./ws";

const MATCH_ID = "demo";

const TABS: Array<{ id: TabId; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: "scoreboard", label: "Scoreboard", icon: BarChart3 },
  { id: "feed", label: "Feed", icon: Activity },
  { id: "predictions", label: "Predict", icon: Target },
  { id: "leaderboard", label: "Board", icon: Trophy },
  { id: "chat", label: "Chat", icon: MessageSquare },
  { id: "ask", label: "Ask AI", icon: Sparkles },
  { id: "admin", label: "Admin", icon: ShieldCheck },
];

export default function App() {
  const { user, token, logout } = useAuth();
  const notif = useWicketNotifications();

  const [activeTab, setActiveTab] = useState<TabId>("scoreboard");
  const [authOpen, setAuthOpen] = useState(false);

  const [scorecard, setScorecard] = useState<Scorecard | null>(null);
  const [balls, setBalls] = useState<BallEvent[]>([]);
  const [chatMessages, setChatMessages] = useState<ChatMsg[]>([]);
  const [leaderboard, setLeaderboard] = useState<LeaderboardEntry[]>([]);
  const [distribution, setDistribution] = useState<Record<PredictionBucket, number>>({
    "0-5": 0,
    "6-10": 0,
    "11+": 0,
  });
  const [predictions, setPredictions] = useState<PredictionItem[]>([]);

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [wsStatus, setWsStatus] = useState<WsStatus>("connecting");
  const [scorePulse, setScorePulse] = useState(false);

  const lastSeqRef = useRef<number>(0);
  const tabButtonRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  const refreshPredictions = useCallback(async () => {
    try {
      const res = await api.getPredictions(MATCH_ID, token);
      setDistribution(res.distribution);
      setPredictions(res.predictions);
    } catch {
      // Non-fatal background refresh
    }
  }, [token]);

  const refreshLeaderboard = useCallback(async () => {
    try {
      const res = await api.getLeaderboard(MATCH_ID);
      setLeaderboard(res.leaderboard);
    } catch {
      // Non-fatal
    }
  }, []);

  // Initial HTTP hydration
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setLoadError("");

    Promise.all([
      api.getMatch(MATCH_ID),
      api.getBalls(MATCH_ID, 0),
      api.getChat(MATCH_ID),
      api.getLeaderboard(MATCH_ID),
    ])
      .then(([matchRes, ballsRes, chatRes, lbRes]) => {
        if (cancelled) return;
        setScorecard(matchRes.scorecard);
        const ascending = ballsRes.balls;
        if (ascending.length > 0) {
          lastSeqRef.current = ascending[ascending.length - 1].seq;
        } else {
          lastSeqRef.current = matchRes.scorecard.last_seq;
        }
        setBalls([...ascending].reverse());
        setChatMessages(chatRes.messages);
        setLeaderboard(lbRes.leaderboard);
      })
      .catch((err) => {
        if (!cancelled) {
          setLoadError(
            err instanceof ApiError
              ? err.message
              : "Could not load live match data. Retrying shortly..."
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  // Refresh predictions whenever auth token changes
  useEffect(() => {
    void refreshPredictions();
  }, [refreshPredictions]);

  // Handle inbound WebSocket events
  const handleWsEvent = useCallback(
    (ev: WsInboundEvent) => {
      switch (ev.type) {
        case "snapshot":
          setScorecard(ev.scorecard);
          if (ev.seq > lastSeqRef.current) lastSeqRef.current = ev.seq;
          break;

        case "ball":
          if (ev.seq > lastSeqRef.current) {
            lastSeqRef.current = ev.seq;
          }
          setScorecard(ev.scorecard);
          setBalls((prev) => {
            if (prev.some((b) => b.seq === ev.ball.seq)) return prev;
            const next = [ev.ball, ...prev];
            return next.slice(0, 120);
          });
          if (!ev.replay) {
            setScorePulse(true);
            window.setTimeout(() => setScorePulse(false), 320);
            if (ev.ball.is_wicket) {
              notif.notifyWicket(
                `WICKET! ${ev.scorecard.batting_team_short} ${ev.scorecard.score}/${ev.scorecard.wickets}`,
                `${ev.ball.bowler} dismisses ${ev.ball.striker} (${ev.ball.over_display})`
              );
            }
          }
          break;

        case "commentary":
          setBalls((prev) =>
            prev.map((b) =>
              b.seq === ev.seq
                ? { ...b, commentary: ev.commentary, commentary_source: ev.source }
                : b
            )
          );
          break;

        case "chat":
          setChatMessages((prev) => {
            if (prev.some((m) => m.id === ev.message.id)) return prev;
            return [...prev.slice(-99), ev.message];
          });
          break;

        case "prediction_update":
          if (ev.distribution) setDistribution(ev.distribution);
          if (ev.settled && ev.settled.length > 0) {
            void refreshPredictions();
          }
          break;

        case "leaderboard_update":
          setLeaderboard(ev.leaderboard);
          break;

        case "innings_summary":
          setScorecard((prev) => {
            if (!prev) return prev;
            const filtered = prev.innings_summaries.filter((s) => s.id !== ev.summary.id);
            return { ...prev, innings_summaries: [ev.summary, ...filtered].slice(0, 4) };
          });
          break;

        case "match_reset":
          setScorecard(ev.scorecard);
          lastSeqRef.current = ev.seq;
          setBalls([]);
          void refreshPredictions();
          void refreshLeaderboard();
          break;

        case "match_state":
          setScorecard(ev.scorecard);
          break;

        default:
          break;
      }
    },
    [notif, refreshLeaderboard, refreshPredictions]
  );

  // Manage persistent WebSocket connection with seq replay
  useEffect(() => {
    const client = new MatchSocketClient(
      MATCH_ID,
      () => lastSeqRef.current,
      handleWsEvent,
      setWsStatus
    );
    client.connect();
    return () => client.disconnect();
  }, [handleWsEvent]);

  // Keyboard navigation for accessible tablist
  const handleTabKeyDown = (e: React.KeyboardEvent, idx: number) => {
    if (e.key === "ArrowRight") {
      e.preventDefault();
      const next = TABS[(idx + 1) % TABS.length];
      setActiveTab(next.id);
      tabButtonRefs.current[next.id]?.focus();
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      const prev = TABS[(idx - 1 + TABS.length) % TABS.length];
      setActiveTab(prev.id);
      tabButtonRefs.current[prev.id]?.focus();
    }
  };

  const latestBall = balls[0];

  return (
    <div className="min-h-screen bg-[#F3F6F4] pb-10">
      <Header
        wsStatus={wsStatus}
        lastSeq={scorecard?.last_seq ?? lastSeqRef.current}
        user={user}
        notifEnabled={notif.enabled}
        notifSupported={notif.supported}
        onToggleNotif={() => void notif.toggle()}
        onOpenAuth={() => setAuthOpen(true)}
        onLogout={() => void logout()}
      />

      <main className="mx-auto max-w-4xl px-3 pt-3 sm:px-5 sm:pt-5">
        {loadError && (
          <div
            role="alert"
            className="mb-3 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-800"
          >
            {loadError}
          </div>
        )}

        {notif.hint && (
          <div
            role="status"
            className="mb-3 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs text-amber-900"
          >
            {notif.hint}
          </div>
        )}

        {loading || !scorecard ? (
          <ScoreboardSkeleton />
        ) : (
          <div className="space-y-4">
            {/* Persistent Hero Scoreboard Banner */}
            <section
              aria-label="Live match score summary"
              className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-pitch-950 via-pitch-900 to-pitch-800 p-4 text-white shadow-hero sm:p-6"
            >
              <div className="flex items-center justify-between gap-2 text-[11px] font-semibold uppercase tracking-wider text-emerald-200/80">
                <span className="truncate">{scorecard.format_label}</span>
                <span className="shrink-0">
                  {scorecard.status === "completed"
                    ? "Completed"
                    : `Innings ${scorecard.current_innings} of 2`}
                </span>
              </div>

              <div className="mt-2.5 flex flex-wrap items-end justify-between gap-4">
                <div>
                  <h1 className="text-sm font-semibold text-emerald-100 sm:text-base">
                    {scorecard.team_a} vs {scorecard.team_b}
                  </h1>
                  <div
                    className={`mt-1 flex items-baseline gap-2.5 ${
                      scorePulse ? "animate-score-pop" : ""
                    }`}
                  >
                    <span className="text-lg font-bold tracking-tight text-emerald-300 sm:text-xl">
                      {scorecard.batting_team_short}
                    </span>
                    <span className="font-mono text-3xl font-extrabold tracking-tight tabular-nums sm:text-4xl">
                      {scorecard.score}/{scorecard.wickets}
                    </span>
                    <span className="font-mono text-sm font-semibold text-emerald-200/90 tabular-nums sm:text-base">
                      ({scorecard.overs_display})
                    </span>
                  </div>
                </div>

                <div className="flex gap-4 text-right">
                  <div>
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-emerald-200/70">
                      CRR
                    </div>
                    <div className="font-mono text-lg font-bold tabular-nums">
                      {scorecard.run_rate.toFixed(2)}
                    </div>
                  </div>
                  {scorecard.target !== null && (
                    <div>
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-amber-300/90">
                        Target {scorecard.target}
                      </div>
                      <div className="font-mono text-lg font-bold text-amber-300 tabular-nums">
                        RRR {(scorecard.required_run_rate ?? 0).toFixed(2)}
                      </div>
                    </div>
                  )}
                </div>
              </div>

              {/* Result / Chase line */}
              {scorecard.result_text ? (
                <p className="mt-2.5 rounded-lg bg-amber-400/20 px-2.5 py-1.5 text-xs font-bold text-amber-200">
                  {scorecard.result_text}
                </p>
              ) : scorecard.target !== null ? (
                <p className="mt-2 text-xs font-medium text-emerald-100/90">
                  {scorecard.batting_team} need{" "}
                  <strong className="font-mono">{scorecard.required_runs}</strong> run(s) from{" "}
                  <strong className="font-mono">{scorecard.balls_remaining}</strong> ball(s)
                </p>
              ) : null}

              {/* Last 6 Balls Strip */}
              <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-white/10 pt-3">
                <div className="flex items-center gap-1.5">
                  <span className="mr-1 text-[10px] font-semibold uppercase tracking-wider text-emerald-200/70">
                    Recent
                  </span>
                  {scorecard.recent_balls.length === 0 ? (
                    <span className="text-xs text-emerald-200/60">Starting soon</span>
                  ) : (
                    scorecard.recent_balls.map((outcome, i) => (
                      <span
                        key={`${outcome}-${i}`}
                        className={`inline-flex h-6 min-w-[24px] items-center justify-center rounded-md px-1 font-mono text-[11px] font-bold tabular-nums ${outcomeBadgeStyle(
                          outcome
                        )}`}
                      >
                        {outcome}
                      </span>
                    ))
                  )}
                </div>

                {latestBall?.commentary && (
                  <p className="max-w-full truncate text-[11px] text-emerald-100/80 sm:max-w-xs">
                    {latestBall.commentary}
                  </p>
                )}
              </div>
            </section>

            {/* Accessible Horizontal Tab Bar */}
            <nav aria-label="Match centre sections">
              <div
                role="tablist"
                aria-label="Krikbuzz Live views"
                className="no-scrollbar flex gap-1.5 overflow-x-auto rounded-2xl bg-white p-1.5 shadow-card"
              >
                {TABS.map((tab, idx) => {
                  const Icon = tab.icon;
                  const active = activeTab === tab.id;
                  return (
                    <button
                      key={tab.id}
                      ref={(el) => {
                        tabButtonRefs.current[tab.id] = el;
                      }}
                      type="button"
                      role="tab"
                      id={`tab-${tab.id}`}
                      aria-selected={active}
                      aria-controls={`panel-${tab.id}`}
                      tabIndex={active ? 0 : -1}
                      onClick={() => setActiveTab(tab.id)}
                      onKeyDown={(e) => handleTabKeyDown(e, idx)}
                      className={`flex shrink-0 items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold transition focus:outline-none focus:ring-2 focus:ring-pitch-500 sm:px-3.5 ${
                        active
                          ? "bg-pitch-900 text-white shadow-sm"
                          : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{tab.label}</span>
                    </button>
                  );
                })}
              </div>
            </nav>

            {/* Active Panel */}
            <div
              role="tabpanel"
              id={`panel-${activeTab}`}
              aria-labelledby={`tab-${activeTab}`}
            >
              {activeTab === "scoreboard" && <ScoreboardTab scorecard={scorecard} />}
              {activeTab === "feed" && <BallFeedTab balls={balls} />}
              {activeTab === "predictions" && (
                <PredictionsTab
                  matchId={MATCH_ID}
                  scorecard={scorecard}
                  user={user}
                  token={token}
                  distribution={distribution}
                  predictions={predictions}
                  onRefresh={refreshPredictions}
                  onOpenAuth={() => setAuthOpen(true)}
                />
              )}
              {activeTab === "leaderboard" && (
                <LeaderboardTab entries={leaderboard} currentUserId={user?.id} />
              )}
              {activeTab === "chat" && (
                <FanChatTab
                  matchId={MATCH_ID}
                  messages={chatMessages}
                  user={user}
                  token={token}
                  onMessageSent={(msg) =>
                    setChatMessages((prev) =>
                      prev.some((m) => m.id === msg.id) ? prev : [...prev, msg]
                    )
                  }
                  onOpenAuth={() => setAuthOpen(true)}
                />
              )}
              {activeTab === "ask" && <AskMatchTab matchId={MATCH_ID} />}
              {activeTab === "admin" && (
                <AdminSimulatePanel
                  matchId={MATCH_ID}
                  scorecard={scorecard}
                  user={user}
                  token={token}
                  onScorecardUpdate={setScorecard}
                  onOpenAuth={() => setAuthOpen(true)}
                />
              )}
            </div>
          </div>
        )}
      </main>

      <AuthModal open={authOpen} onClose={() => setAuthOpen(false)} />
    </div>
  );
}
