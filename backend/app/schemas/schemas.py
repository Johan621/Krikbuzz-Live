from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

# --- Auth ---

class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    name: str = Field(min_length=1, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    role: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    token: str
    user: UserOut


# --- Balls & Matches ---

class BallOut(BaseModel):
    id: str
    match_id: str
    seq: int
    innings: int
    over: int
    over_number: int
    ball: int
    ball_number: int
    runs: int
    total_runs: int
    bat_runs: int
    extras: int
    extra_runs: int
    extra_type: str | None = None
    is_legal: bool
    is_wicket: bool
    wicket_type: str | None = None
    dismissed_player: str | None = None
    striker: str
    non_striker: str
    bowler: str
    event_code: str
    commentary: str | None = None
    created_at: datetime
    timestamp: datetime


class BallsResponse(BaseModel):
    balls: list[BallOut]


class BatterStat(BaseModel):
    name: str
    runs: int
    balls: int
    fours: int
    sixes: int
    strike_rate: float
    is_out: bool
    dismissal: str | None = None
    on_strike: bool = False


class BowlerStat(BaseModel):
    name: str
    overs: str
    legal_balls: int
    runs_conceded: int
    wickets: int
    economy: float
    wides: int
    noballs: int
    is_current: bool = False


class OverSummary(BaseModel):
    innings: int
    over: int
    runs: int
    wickets: int
    balls: list[str]
    cumulative_runs: int
    run_rate: float


class InningsState(BaseModel):
    innings_number: int
    batting_team: str
    bowling_team: str
    runs: int
    wickets: int
    legal_balls: int
    overs: str
    run_rate: float
    extras: int
    target: int | None = None
    required_runs: int | None = None
    required_run_rate: float | None = None
    status: str
    current_over: int
    current_ball_in_over: int
    batters: list[BatterStat]
    current_batters: list[BatterStat]
    bowlers: list[BowlerStat]
    current_bowler: BowlerStat | None = None
    recent_balls: list[BallOut]
    over_summaries: list[OverSummary]


class MatchSummaryOut(BaseModel):
    id: str
    title: str
    format: str
    venue: str
    team_a: str
    team_b: str
    team_a_short: str
    team_b_short: str
    max_overs: int
    status: str
    current_innings: int
    last_seq: int
    toss_winner: str
    toss_decision: str
    result_text: str | None = None
    score_summary: str
    overs: str
    run_rate: float
    batting_team: str
    innings: list[dict]


class MatchDetailOut(MatchSummaryOut):
    current_state: InningsState
    all_innings_states: list[InningsState]


class SimulateRequest(BaseModel):
    count: int = Field(default=1, ge=1, le=30)
    seed: int | None = None


# --- Predictions & Leaderboard ---

PredictionBucket = Literal["0-5", "6-10", "11+"]


class PredictionRequest(BaseModel):
    innings: int = Field(ge=1, le=2)
    over: int = Field(ge=1, le=50)
    bucket: PredictionBucket


class PredictionOut(BaseModel):
    id: str
    match_id: str
    user_id: str
    innings: int
    over: int
    bucket: str
    status: str
    actual_runs: int | None = None
    actual_bucket: str | None = None
    points: int | None = None
    is_exact: bool | None = None
    created_at: datetime


class LeaderboardEntry(BaseModel):
    rank: int
    user_id: str
    username: str
    total_points: int
    correct_predictions: int
    total_predictions: int
    is_current_user: bool = False


class LeaderboardResponse(BaseModel):
    leaderboard: list[LeaderboardEntry]
    current_user_rank: int | None = None
    current_user_points: int = 0


# --- Chat ---

class ChatMessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class ChatMessageOut(BaseModel):
    id: str
    match_id: str
    user_id: str
    user_name: str
    user_role: str
    text: str
    moderation_status: str
    created_at: datetime


class ChatHistoryResponse(BaseModel):
    messages: list[ChatMessageOut]


# --- AI ---

class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)


class AskResponse(BaseModel):
    answer: str
    grounded: bool = True
    provider: str = "gemini"
    facts_used: list[str] = []


class InningsSummaryOut(BaseModel):
    innings_number: int
    highlights: list[str]
    best_batting: str
    best_bowling: str
    turning_points: str
    provider: str
    created_at: datetime


# --- Health ---

class HealthResponse(BaseModel):
    status: str
