from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.entities import Ball, Innings, Match
from app.schemas.schemas import (
    BallOut,
    BatterStat,
    BowlerStat,
    InningsState,
    MatchDetailOut,
    MatchSummaryOut,
    OverSummary,
)


def format_overs(legal_balls: int) -> str:
    completed = legal_balls // 6
    rem = legal_balls % 6
    return f"{completed}.{rem}"


def calc_run_rate(runs: int, legal_balls: int) -> float:
    if legal_balls <= 0:
        return 0.0
    return round(runs / (legal_balls / 6.0), 2)


def ball_to_out(ball: Ball) -> BallOut:
    commentary = ball.commentary
    if not commentary and ball.ai_commentary is not None:
        commentary = ball.ai_commentary.text
    ts = ball.created_at or datetime.now(timezone.utc)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return BallOut(
        id=ball.id,
        match_id=ball.match_id,
        seq=ball.seq,
        innings=ball.innings,
        over=ball.over_number,
        over_number=ball.over_number,
        ball=ball.ball_number,
        ball_number=ball.ball_number,
        runs=ball.total_runs,
        total_runs=ball.total_runs,
        bat_runs=ball.bat_runs,
        extras=ball.extra_runs,
        extra_runs=ball.extra_runs,
        extra_type=ball.extra_type,
        is_legal=ball.is_legal,
        is_wicket=ball.is_wicket,
        wicket_type=ball.wicket_type,
        dismissed_player=ball.dismissed_player,
        striker=ball.striker,
        non_striker=ball.non_striker,
        bowler=ball.bowler,
        event_code=ball.event_code,
        commentary=commentary,
        created_at=ts,
        timestamp=ts,
    )


def compute_innings_state(innings: Innings, balls: list[Ball], max_overs: int = 20) -> InningsState:
    ordered = sorted(balls, key=lambda b: b.seq)
    total_runs = 0
    wickets = 0
    legal_balls = 0
    extras = 0

    batters: dict[str, dict] = {}
    bowlers: dict[str, dict] = {}
    over_map: dict[int, dict] = defaultdict(lambda: {"runs": 0, "wickets": 0, "balls": [], "cum": 0, "legal_end": 0})

    def ensure_batter(name: str) -> dict:
        if name not in batters:
            batters[name] = {
                "name": name,
                "runs": 0,
                "balls": 0,
                "fours": 0,
                "sixes": 0,
                "is_out": False,
                "dismissal": None,
                "order": len(batters),
            }
        return batters[name]

    def ensure_bowler(name: str) -> dict:
        if name not in bowlers:
            bowlers[name] = {
                "name": name,
                "legal_balls": 0,
                "runs_conceded": 0,
                "wickets": 0,
                "wides": 0,
                "noballs": 0,
                "order": len(bowlers),
            }
        return bowlers[name]

    last_striker = None
    last_non_striker = None
    last_bowler = None

    for b in ordered:
        total_runs += b.total_runs
        extras += b.extra_runs
        if b.is_legal:
            legal_balls += 1
        if b.is_wicket:
            wickets += 1

        bat = ensure_batter(b.striker)
        ensure_batter(b.non_striker)
        bat["runs"] += b.bat_runs
        # Wides do not count as a ball faced by the batter; no-balls do
        if b.extra_type != "wide":
            bat["balls"] += 1
        if b.bat_runs == 4 and b.extra_type not in ("bye", "legbye"):
            bat["fours"] += 1
        elif b.bat_runs == 6 and b.extra_type not in ("bye", "legbye"):
            bat["sixes"] += 1

        if b.is_wicket:
            dismissed_name = b.dismissed_player or b.striker
            d_bat = ensure_batter(dismissed_name)
            d_bat["is_out"] = True
            d_bat["dismissal"] = b.wicket_type or "out"

        bwl = ensure_bowler(b.bowler)
        if b.is_legal:
            bwl["legal_balls"] += 1
        # Byes and leg-byes are not conceded by the bowler
        if b.extra_type not in ("bye", "legbye"):
            bwl["runs_conceded"] += b.total_runs
        if b.extra_type == "wide":
            bwl["wides"] += 1
        elif b.extra_type == "noball":
            bwl["noballs"] += 1
        if b.is_wicket and (b.wicket_type or "").lower() != "run out":
            bwl["wickets"] += 1

        ov = over_map[b.over_number]
        ov["runs"] += b.total_runs
        if b.is_wicket:
            ov["wickets"] += 1
        ov["balls"].append(b.event_code)
        ov["cum"] = total_runs
        ov["legal_end"] = legal_balls

        last_striker = b.striker
        last_non_striker = b.non_striker
        last_bowler = b.bowler

    # Build batter stats
    batter_stats: list[BatterStat] = []
    for raw in sorted(batters.values(), key=lambda x: x["order"]):
        sr = round((raw["runs"] / raw["balls"]) * 100.0, 2) if raw["balls"] > 0 else 0.0
        batter_stats.append(
            BatterStat(
                name=raw["name"],
                runs=raw["runs"],
                balls=raw["balls"],
                fours=raw["fours"],
                sixes=raw["sixes"],
                strike_rate=sr,
                is_out=raw["is_out"],
                dismissal=raw["dismissal"],
                on_strike=(raw["name"] == last_striker and not raw["is_out"]),
            )
        )

    # Current batters (not out; prioritize striker and non-striker from last ball)
    current_batters = [b for b in batter_stats if not b.is_out and b.name in (last_striker, last_non_striker)]
    if len(current_batters) < 2:
        for b in batter_stats:
            if not b.is_out and b not in current_batters:
                current_batters.append(b)
                if len(current_batters) == 2:
                    break

    # Build bowler stats
    bowler_stats: list[BowlerStat] = []
    for raw in sorted(bowlers.values(), key=lambda x: x["order"]):
        econ = calc_run_rate(raw["runs_conceded"], raw["legal_balls"])
        bowler_stats.append(
            BowlerStat(
                name=raw["name"],
                overs=format_overs(raw["legal_balls"]),
                legal_balls=raw["legal_balls"],
                runs_conceded=raw["runs_conceded"],
                wickets=raw["wickets"],
                economy=econ,
                wides=raw["wides"],
                noballs=raw["noballs"],
                is_current=(raw["name"] == last_bowler),
            )
        )
    current_bowler = next((bw for bw in bowler_stats if bw.name == last_bowler), None)

    over_summaries = [
        OverSummary(
            innings=innings.innings_number,
            over=ov_num,
            runs=data["runs"],
            wickets=data["wickets"],
            balls=data["balls"],
            cumulative_runs=data["cum"],
            run_rate=calc_run_rate(data["cum"], data["legal_end"]),
        )
        for ov_num, data in sorted(over_map.items())
    ]

    required_runs = None
    required_rr = None
    if innings.target is not None:
        required_runs = max(0, innings.target - total_runs)
        balls_left = max(0, max_overs * 6 - legal_balls)
        required_rr = round(required_runs / (balls_left / 6.0), 2) if balls_left > 0 else 0.0

    current_over = (legal_balls // 6) + 1
    current_ball_in_over = legal_balls % 6
    recent_balls = [ball_to_out(b) for b in ordered[-12:]][::-1]

    return InningsState(
        innings_number=innings.innings_number,
        batting_team=innings.batting_team,
        bowling_team=innings.bowling_team,
        runs=total_runs,
        wickets=wickets,
        legal_balls=legal_balls,
        overs=format_overs(legal_balls),
        run_rate=calc_run_rate(total_runs, legal_balls),
        extras=extras,
        target=innings.target,
        required_runs=required_runs,
        required_run_rate=required_rr,
        status=innings.status,
        current_over=min(current_over, max_overs),
        current_ball_in_over=current_ball_in_over,
        batters=batter_stats,
        current_batters=current_batters,
        bowlers=bowler_stats,
        current_bowler=current_bowler,
        recent_balls=recent_balls,
        over_summaries=over_summaries,
    )


def build_match_summary(db: Session, match: Match) -> MatchSummaryOut:
    innings_rows = (
        db.query(Innings)
        .filter(Innings.match_id == match.id)
        .order_by(Innings.innings_number.asc())
        .all()
    )
    innings_list = []
    active = None
    for inn in innings_rows:
        item = {
            "innings_number": inn.innings_number,
            "batting_team": inn.batting_team,
            "bowling_team": inn.bowling_team,
            "runs": inn.runs,
            "wickets": inn.wickets,
            "overs": format_overs(inn.legal_balls),
            "legal_balls": inn.legal_balls,
            "run_rate": calc_run_rate(inn.runs, inn.legal_balls),
            "extras": inn.extras,
            "target": inn.target,
            "status": inn.status,
        }
        innings_list.append(item)
        if inn.innings_number == match.current_innings:
            active = item

    if active is None and innings_list:
        active = innings_list[-1]

    if active:
        score_summary = f"{active['runs']}/{active['wickets']}"
        overs = active["overs"]
        rr = active["run_rate"]
        batting_team = active["batting_team"]
    else:
        score_summary = "0/0"
        overs = "0.0"
        rr = 0.0
        batting_team = match.team_a

    return MatchSummaryOut(
        id=match.id,
        title=match.title,
        format=match.format,
        venue=match.venue,
        team_a=match.team_a,
        team_b=match.team_b,
        team_a_short=match.team_a_short,
        team_b_short=match.team_b_short,
        max_overs=match.max_overs,
        status=match.status,
        current_innings=match.current_innings,
        last_seq=match.last_seq,
        toss_winner=match.toss_winner,
        toss_decision=match.toss_decision,
        result_text=match.result_text,
        score_summary=score_summary,
        overs=overs,
        run_rate=rr,
        batting_team=batting_team,
        innings=innings_list,
    )


def build_match_detail(db: Session, match: Match) -> MatchDetailOut:
    summary = build_match_summary(db, match)
    innings_rows = (
        db.query(Innings)
        .filter(Innings.match_id == match.id)
        .order_by(Innings.innings_number.asc())
        .all()
    )
    all_balls = (
        db.query(Ball)
        .filter(Ball.match_id == match.id)
        .order_by(Ball.seq.asc())
        .all()
    )
    balls_by_inn: dict[int, list[Ball]] = defaultdict(list)
    for b in all_balls:
        balls_by_inn[b.innings].append(b)

    states: list[InningsState] = [
        compute_innings_state(inn, balls_by_inn[inn.innings_number], match.max_overs)
        for inn in innings_rows
    ]
    current_state = next(
        (s for s in states if s.innings_number == match.current_innings),
        states[-1],
    )
    return MatchDetailOut(
        **summary.model_dump(),
        current_state=current_state,
        all_innings_states=states,
    )


def recompute_innings_totals(db: Session, match_id: str, innings_number: int) -> tuple[int, int, int, int]:
    """Recompute authoritative totals straight from persisted Ball records."""
    balls = (
        db.query(Ball)
        .filter(Ball.match_id == match_id, Ball.innings == innings_number)
        .all()
    )
    runs = sum(b.total_runs for b in balls)
    wickets = sum(1 for b in balls if b.is_wicket)
    legal_balls = sum(1 for b in balls if b.is_legal)
    extras = sum(b.extra_runs for b in balls)
    return runs, wickets, legal_balls, extras
