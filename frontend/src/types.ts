export interface User {
  id: number;
  email: string;
  name: string;
  role: "fan" | "admin";
}

export interface BatterStats {
  id: number;
  name: string;
  order_index: number;
  runs: number;
  balls: number;
  fours: number;
  sixes: number;
  strike_rate: number;
  is_out: boolean;
  dismissal: string;
  on_strike: boolean;
  at_crease: boolean;
}

export interface BowlerStats {
  id: number;
  name: string;
  legal_balls: number;
  overs: string;
  runs: number;
  wickets: number;
  dots: number;
  extras: number;
  economy: number;
  is_current: boolean;
}

export interface FallOfWicket {
  wicket: number;
  score: number;
  over: string;
  player: string;
}

export interface InningsSummary {
  id: number;
  innings: number;
  loop_number: number;
  batting_team: string;
  runs: number;
  wickets: number;
  overs_display: string;
  summary_text: string;
  highlights: string[];
  source: string;
  created_at: string;
}

export interface Scorecard {
  match_id: string;
  title: string;
  format_label: string;
  venue: string;
  team_a: string;
  team_a_short: string;
  team_b: string;
  team_b_short: string;
  batting_team: string;
  batting_team_short: string;
  bowling_team: string;
  bowling_team_short: string;
  total_overs: number;
  status: "live" | "innings_break" | "completed";
  current_innings: number;
  target: number | null;
  required_runs: number | null;
  required_run_rate: number | null;
  balls_remaining: number;
  last_seq: number;
  loop_count: number;
  auto_simulate: boolean;
  result_text: string;
  next_open_over: number | null;
  completed_overs: number;
  started_overs: number[];
  score: number;
  wickets: number;
  legal_balls: number;
  overs_display: string;
  run_rate: number;
  extras: number;
  wides: number;
  noballs: number;
  fours: number;
  sixes: number;
  dots: number;
  recent_balls: string[];
  batters: BatterStats[];
  bowlers: BowlerStats[];
  fall_of_wickets: FallOfWicket[];
  top_scorer: BatterStats | null;
  best_bowler: BowlerStats | null;
  most_economic_bowler: BowlerStats | null;
  first_innings: {
    batting_team: string;
    score: number;
    wickets: number;
    overs_display: string;
    run_rate: number;
    batters: BatterStats[];
    bowlers: BowlerStats[];
    extras: number;
  } | null;
  innings_summaries: InningsSummary[];
}

export interface MatchListItem {
  id: string;
  slug: string;
  title: string;
  format_label: string;
  venue: string;
  team_a: string;
  team_a_short: string;
  team_b: string;
  team_b_short: string;
  status: string;
  current_innings: number;
  batting_team: string;
  bowling_team: string;
  total_overs: number;
  last_seq: number;
  score: number;
  wickets: number;
  overs_display: string;
  run_rate: number;
  scorecard: Scorecard;
}

export interface BallEvent {
  id: number;
  seq: number;
  match_id: string;
  innings: number;
  over_number: number;
  legal_ball_in_over: number;
  over_display: string;
  is_legal: boolean;
  extra_type: string;
  bat_runs: number;
  extra_runs: number;
  total_runs: number;
  is_wicket: boolean;
  wicket_type: string;
  striker: string;
  non_striker: string;
  bowler: string;
  dismissed_batter: string | null;
  display_outcome: string;
  commentary: string;
  commentary_source: string;
  created_at: string;
}

export type PredictionBucket = "0-5" | "6-10" | "11+";

export interface PredictionItem {
  id: number;
  match_id: string;
  user_id: number;
  innings: number;
  over: number;
  bucket: PredictionBucket;
  actual_runs: number | null;
  actual_bucket: string;
  points: number | null;
  outcome: "pending" | "exact" | "near" | "miss";
  created_at: string;
  settled_at: string | null;
}

export interface LeaderboardEntry {
  rank: number;
  user_id: number;
  name: string;
  points: number;
  exact_hits: number;
  near_hits: number;
  total_predictions: number;
}

export interface ChatMsg {
  id: number;
  match_id: string;
  user_id: number;
  user_name: string;
  user_role: "fan" | "admin";
  text: string;
  created_at: string;
}

export interface AskMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  grounded?: boolean;
}

export type WsStatus = "connecting" | "connected" | "reconnecting" | "offline";

export type TabId = "scoreboard" | "feed" | "predictions" | "leaderboard" | "chat" | "ask" | "admin";
