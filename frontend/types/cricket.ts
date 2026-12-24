export interface User {
  id: string;
  email: string;
  name: string;
  role: "fan" | "admin" | string;
  created_at: string;
}

export interface AuthResponse {
  token: string;
  user: User;
}

export interface BallEvent {
  id: string;
  match_id: string;
  seq: number;
  innings: number;
  over: number;
  over_number: number;
  ball: number;
  ball_number: number;
  runs: number;
  total_runs: number;
  bat_runs: number;
  extras: number;
  extra_runs: number;
  extra_type: string | null;
  is_legal: boolean;
  is_wicket: boolean;
  wicket_type: string | null;
  dismissed_player: string | null;
  striker: string;
  non_striker: string;
  bowler: string;
  event_code: string;
  commentary: string | null;
  created_at: string;
  timestamp: string;
  replayed?: boolean;
}

export interface BatterStat {
  name: string;
  runs: number;
  balls: number;
  fours: number;
  sixes: number;
  strike_rate: number;
  is_out: boolean;
  dismissal: string | null;
  on_strike: boolean;
}

export interface BowlerStat {
  name: string;
  overs: string;
  legal_balls: number;
  runs_conceded: number;
  wickets: number;
  economy: number;
  wides: number;
  noballs: number;
  is_current: boolean;
}

export interface OverSummary {
  innings: number;
  over: number;
  runs: number;
  wickets: number;
  balls: string[];
  cumulative_runs: number;
  run_rate: number;
}

export interface InningsState {
  innings_number: number;
  batting_team: string;
  bowling_team: string;
  runs: number;
  wickets: number;
  legal_balls: number;
  overs: string;
  run_rate: number;
  extras: number;
  target: number | null;
  required_runs: number | null;
  required_run_rate: number | null;
  status: string;
  current_over: number;
  current_ball_in_over: number;
  batters: BatterStat[];
  current_batters: BatterStat[];
  bowlers: BowlerStat[];
  current_bowler: BowlerStat | null;
  recent_balls: BallEvent[];
  over_summaries: OverSummary[];
}

export interface MatchSummary {
  id: string;
  title: string;
  format: string;
  venue: string;
  team_a: string;
  team_b: string;
  team_a_short: string;
  team_b_short: string;
  max_overs: number;
  status: string;
  current_innings: number;
  last_seq: number;
  toss_winner: string;
  toss_decision: string;
  result_text: string | null;
  score_summary: string;
  overs: string;
  run_rate: number;
  batting_team: string;
  innings: Array<{
    innings_number: number;
    batting_team: string;
    bowling_team: string;
    runs: number;
    wickets: number;
    overs: string;
    legal_balls: number;
    run_rate: number;
    extras: number;
    target: number | null;
    status: string;
  }>;
}

export interface MatchDetail extends MatchSummary {
  current_state: InningsState;
  all_innings_states: InningsState[];
}

export type PredictionBucket = "0-5" | "6-10" | "11+";

export interface Prediction {
  id: string;
  match_id: string;
  user_id: string;
  innings: number;
  over: number;
  bucket: PredictionBucket;
  status: "submitted" | "locked" | "scored" | string;
  actual_runs: number | null;
  actual_bucket: string | null;
  points: number | null;
  is_exact: boolean | null;
  created_at: string;
}

export interface LeaderboardEntry {
  rank: number;
  user_id: string;
  username: string;
  total_points: number;
  correct_predictions: number;
  total_predictions: number;
  is_current_user: boolean;
}

export interface LeaderboardResponse {
  leaderboard: LeaderboardEntry[];
  current_user_rank: number | null;
  current_user_points: number;
}

export interface ChatMessage {
  id: string;
  match_id: string;
  user_id: string;
  user_name: string;
  user_role: string;
  text: string;
  moderation_status: string;
  created_at: string;
}

export interface AskResponse {
  answer: string;
  grounded: boolean;
  provider: string;
  facts_used: string[];
}

export interface InningsSummaryData {
  innings_number: number;
  highlights: string[];
  best_batting: string;
  best_bowling: string;
  turning_points: string;
  provider: string;
  created_at: string;
}

export type WsStatus = "connecting" | "live" | "reconnecting" | "offline";
