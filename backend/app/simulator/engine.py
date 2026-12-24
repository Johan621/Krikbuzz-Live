import asyncio
import logging
import random
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.ai.worker import AIWorker
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.entities import Ball, Innings, Match
from app.services.prediction_service import lock_over_predictions, score_over_predictions
from app.services.scoring_service import ball_to_out, recompute_innings_totals
from app.simulator.teams import DEMO_MATCH, TEAM_SQUADS
from app.websocket.manager import ConnectionManager

logger = logging.getLogger("krikbuzz.simulator")
settings = get_settings()

# Realistic T20 delivery probability distribution (code, bat_runs, extra_runs, extra_type, is_legal, is_wicket, weight)
_DELIVERY_OUTCOMES = [
    ("0", 0, 0, None, True, False, 30),
    ("1", 1, 0, None, True, False, 31),
    ("2", 2, 0, None, True, False, 9),
    ("3", 3, 0, None, True, False, 2),
    ("4", 4, 0, None, True, False, 11),
    ("6", 6, 0, None, True, False, 6),
    ("W", 0, 0, None, True, True, 4.5),
    ("Wd", 0, 1, "wide", False, False, 3.5),
    ("Nb", 0, 1, "noball", False, False, 1.0),
    ("Nb4", 4, 1, "noball", False, False, 0.3),
    ("Lb", 0, 1, "legbye", True, False, 1.2),
    ("B", 0, 1, "bye", True, False, 0.5),
]
_WICKET_TYPES = ["caught", "bowled", "lbw", "caught", "run out", "stumped"]


def ensure_demo_match(db: Session) -> Match:
    from sqlalchemy.exc import IntegrityError

    match = db.query(Match).filter(Match.id == DEMO_MATCH["id"]).first()
    if match:
        return match
    match = Match(
        id=DEMO_MATCH["id"],
        title=DEMO_MATCH["title"],
        format=DEMO_MATCH["format"],
        venue=DEMO_MATCH["venue"],
        team_a=DEMO_MATCH["team_a"],
        team_b=DEMO_MATCH["team_b"],
        team_a_short=DEMO_MATCH["team_a_short"],
        team_b_short=DEMO_MATCH["team_b_short"],
        max_overs=DEMO_MATCH["max_overs"],
        status="live",
        current_innings=1,
        last_seq=0,
        toss_winner=DEMO_MATCH["toss_winner"],
        toss_decision=DEMO_MATCH["toss_decision"],
    )
    db.add(match)
    try:
        db.flush()
        inn1 = Innings(
            match_id=match.id,
            innings_number=1,
            batting_team=match.team_a,
            bowling_team=match.team_b,
            status="in_progress",
        )
        db.add(inn1)
        db.commit()
        db.refresh(match)
        return match
    except IntegrityError:
        db.rollback()
        return db.query(Match).filter(Match.id == DEMO_MATCH["id"]).first()


def _pick_players_from_history(db: Session, match: Match, inn: Innings) -> tuple[str, str, str]:
    """Derive active striker, non-striker, and bowler deterministically from DB balls."""
    bat_squad = TEAM_SQUADS.get(inn.batting_team, TEAM_SQUADS["Mumbai Strikers"])["batters"]
    bwl_squad = TEAM_SQUADS.get(inn.bowling_team, TEAM_SQUADS["Bengaluru Titans"])["bowlers"]

    balls = (
        db.query(Ball)
        .filter(Ball.match_id == match.id, Ball.innings == inn.innings_number)
        .order_by(Ball.seq.asc())
        .all()
    )

    if not balls:
        return bat_squad[0], bat_squad[1], bwl_squad[0]

    dismissed = set()
    for b in balls:
        if b.is_wicket:
            dismissed.add(b.dismissed_player or b.striker)

    last = balls[-1]
    striker = last.striker
    non_striker = last.non_striker
    next_bat_idx = 2

    def _next_batter() -> str:
        nonlocal next_bat_idx
        used = dismissed | {striker, non_striker}
        for name in bat_squad:
            if name not in used:
                next_bat_idx += 1
                return name
        return bat_squad[next_bat_idx % len(bat_squad)]

    if last.is_wicket:
        dismissed_name = last.dismissed_player or last.striker
        if dismissed_name == striker:
            striker = _next_batter()
        else:
            non_striker = _next_batter()

    # Rotate strike on odd bat_runs or odd legbye/bye
    runs_for_strike = last.bat_runs + (last.extra_runs if last.extra_type in ("bye", "legbye") else 0)
    if runs_for_strike % 2 == 1:
        striker, non_striker = non_striker, striker

    # End of over swap & bowler rotation
    legal_balls_in_inn = sum(1 for b in balls if b.is_legal)
    completed_overs = legal_balls_in_inn // 6
    if legal_balls_in_inn > 0 and legal_balls_in_inn % 6 == 0 and last.is_legal:
        striker, non_striker = non_striker, striker
        bowler = bwl_squad[completed_overs % len(bwl_squad)]
    else:
        bowler = bwl_squad[completed_overs % len(bwl_squad)]

    return striker, non_striker, bowler


def _reset_match_for_continuous_demo(db: Session, match: Match) -> Innings:
    """
    When the demo match completes both innings, start a fresh innings 1 while keeping
    `match.last_seq` strictly monotonically increasing so reconnecting or connected
    clients NEVER ignore newly delivered balls due to `seq <= max_sent_seq`.
    """
    db.query(Innings).filter(Innings.match_id == match.id).delete()
    db.query(Ball).filter(Ball.match_id == match.id).delete()
    match.current_innings = 1
    match.status = "live"
    match.result_text = None
    # Intentionally preserve match.last_seq monotonically across demo restarts!
    inn1 = Innings(
        match_id=match.id,
        innings_number=1,
        batting_team=match.team_a,
        bowling_team=match.team_b,
        status="in_progress",
    )
    db.add(inn1)
    db.flush()
    return inn1


def generate_next_ball(
    db: Session,
    match_id: str,
    rng: random.Random | None = None,
    seed: int | None = None,
    auto_restart_demo: bool = True,
) -> tuple[dict, list[dict], int | None]:
    """
    Persist ONE delivery transactionally, update innings totals, lock/score predictions,
    handle innings transitions, and return:
    (ball_ws_event, prediction_score_events, completed_innings_number_if_any)
    """
    if rng is None:
        rng = random.Random(seed)

    query = db.query(Match).filter(Match.id == match_id)
    if not settings.is_sqlite:
        query = query.with_for_update()
    match = query.first()
    if not match:
        raise ValueError(f"Match '{match_id}' not found")

    was_reset = False
    if match.status == "completed":
        if auto_restart_demo and match.id == settings.DEMO_MATCH_ID:
            inn = _reset_match_for_continuous_demo(db, match)
            was_reset = True
        else:
            raise ValueError(f"Match '{match_id}' is already completed")
    else:
        inn = (
            db.query(Innings)
            .filter(Innings.match_id == match.id, Innings.innings_number == match.current_innings)
            .first()
        )
        if not inn:
            inn = Innings(
                match_id=match.id,
                innings_number=match.current_innings,
                batting_team=match.team_a if match.current_innings == 1 else match.team_b,
                bowling_team=match.team_b if match.current_innings == 1 else match.team_a,
                status="in_progress",
            )
            db.add(inn)
            db.flush()

    over_number = (inn.legal_balls // 6) + 1
    ball_slot_before = inn.legal_balls % 6

    # Automatically lock predictions when the over begins!
    if ball_slot_before == 0:
        lock_over_predictions(db, match.id, inn.innings_number, over_number)

    striker, non_striker, bowler = _pick_players_from_history(db, match, inn)

    weights = [o[6] for o in _DELIVERY_OUTCOMES]
    code, bat_runs, extra_runs, extra_type, is_legal, is_wicket, _ = rng.choices(
        _DELIVERY_OUTCOMES, weights=weights, k=1
    )[0]
    total_runs = bat_runs + extra_runs

    wicket_type = None
    dismissed_player = None
    if is_wicket:
        wicket_type = rng.choice(_WICKET_TYPES)
        dismissed_player = striker

    # Ball number slot in over (1..6 for legal balls; current next slot for wides/noballs)
    ball_number = ball_slot_before + 1
    display_code = "4" if code == "Nb4" else code
    if code == "Nb4":
        display_code = "Nb+4"

    match.last_seq += 1
    new_seq = match.last_seq

    ball = Ball(
        match_id=match.id,
        seq=new_seq,
        innings=inn.innings_number,
        over_number=over_number,
        ball_number=ball_number,
        total_runs=total_runs,
        bat_runs=bat_runs,
        extra_runs=extra_runs,
        extra_type=extra_type,
        is_legal=is_legal,
        is_wicket=is_wicket,
        wicket_type=wicket_type,
        dismissed_player=dismissed_player,
        striker=striker,
        non_striker=non_striker,
        bowler=bowler,
        event_code=display_code,
        commentary=None,
    )
    db.add(ball)
    db.flush()

    # Recompute authoritative innings totals from persisted Ball rows
    runs, wickets, legal_balls, extras = recompute_innings_totals(db, match.id, inn.innings_number)
    inn.runs = runs
    inn.wickets = wickets
    inn.legal_balls = legal_balls
    inn.extras = extras

    # Check if this over just completed (6 legal balls bowled in this over)
    prediction_events: list[dict] = []
    if is_legal and legal_balls > 0 and legal_balls % 6 == 0:
        over_balls = (
            db.query(Ball)
            .filter(
                Ball.match_id == match.id,
                Ball.innings == inn.innings_number,
                Ball.over_number == over_number,
            )
            .all()
        )
        over_total_runs = sum(b.total_runs for b in over_balls)
        prediction_events = score_over_predictions(
            db, match.id, inn.innings_number, over_number, over_total_runs
        )

    # Check innings transition / match completion
    completed_innings_num: int | None = None
    target_chased = inn.target is not None and inn.runs >= inn.target
    innings_over = inn.wickets >= 10 or inn.legal_balls >= match.max_overs * 6 or target_chased

    if innings_over:
        inn.status = "completed"
        inn.completed_at = datetime.now(timezone.utc)
        completed_innings_num = inn.innings_number
        if inn.innings_number == 1:
            match.current_innings = 2
            inn2 = Innings(
                match_id=match.id,
                innings_number=2,
                batting_team=match.team_b,
                bowling_team=match.team_a,
                target=inn.runs + 1,
                status="in_progress",
            )
            db.add(inn2)
        else:
            match.status = "completed"
            inn1 = (
                db.query(Innings)
                .filter(Innings.match_id == match.id, Innings.innings_number == 1)
                .first()
            )
            if target_chased:
                wkts_left = 10 - inn.wickets
                match.result_text = f"{inn.batting_team} won by {wkts_left} wicket{'s' if wkts_left != 1 else ''}"
            elif inn1 and inn1.runs > inn.runs:
                margin = inn1.runs - inn.runs
                match.result_text = f"{inn1.batting_team} won by {margin} run{'s' if margin != 1 else ''}"
            else:
                match.result_text = "Match tied!"

    db.commit()
    db.refresh(ball)

    ball_payload = ball_to_out(ball).model_dump(mode="json")
    ball_payload["type"] = "ball"
    ball_payload["innings_score"] = f"{inn.runs}/{inn.wickets}"
    ball_payload["innings_overs"] = f"{inn.legal_balls // 6}.{inn.legal_balls % 6}"
    ball_payload["innings_runs"] = inn.runs
    ball_payload["innings_wickets"] = inn.wickets
    ball_payload["innings_extras"] = inn.extras
    ball_payload["match_status"] = match.status
    ball_payload["match_reset"] = was_reset
    return ball_payload, prediction_events, completed_innings_num


class BallSimulator:
    """Autonomous background simulator for the `demo` match with Redis leader lock & per-match serialization."""

    def __init__(self, ws_manager: ConnectionManager, ai_worker: AIWorker):
        self.ws_manager = ws_manager
        self.ai_worker = ai_worker
        self._task: asyncio.Task | None = None
        self._running = False
        self._match_locks: dict[str, asyncio.Lock] = {}
        self._instance_id = str(uuid.uuid4())
        self._leader_key = "krikbuzz:sim:leader"
        self._rng = random.Random(settings.SIMULATOR_SEED) if settings.SIMULATOR_SEED is not None else random.Random()

    def _get_lock(self, match_id: str) -> asyncio.Lock:
        lock = self._match_locks.get(match_id)
        if lock is None:
            lock = asyncio.Lock()
            self._match_locks[match_id] = lock
        return lock

    async def _try_acquire_leader_lock(self) -> bool:
        redis_client = self.ws_manager.pubsub.redis_client
        if redis_client is None:
            return True  # Single-instance local mode
        ttl_ms = max(4000, int(settings.SIMULATOR_INTERVAL_SECONDS * 2500))
        try:
            acquired = await redis_client.set(self._leader_key, self._instance_id, nx=True, px=ttl_ms)
            if acquired:
                return True
            current = await redis_client.get(self._leader_key)
            if current == self._instance_id:
                await redis_client.pexpire(self._leader_key, ttl_ms)
                return True
            return False
        except Exception:
            return True

    def start(self) -> None:
        if not settings.SIMULATOR_ENABLED or self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop(), name="demo-ball-simulator")
        logger.info(
            "Ball simulator started for match=%s interval=%.2fs instance=%s",
            settings.DEMO_MATCH_ID,
            settings.SIMULATOR_INTERVAL_SECONDS,
            self._instance_id[:8],
        )

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        redis_client = self.ws_manager.pubsub.redis_client
        if redis_client is not None:
            try:
                current = await redis_client.get(self._leader_key)
                if current == self._instance_id:
                    await redis_client.delete(self._leader_key)
            except Exception:
                pass

    async def _loop(self) -> None:
        while self._running:
            try:
                await asyncio.sleep(settings.SIMULATOR_INTERVAL_SECONDS)
                if await self._try_acquire_leader_lock():
                    await self.step(settings.DEMO_MATCH_ID)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Simulator tick error")

    async def step(self, match_id: str, seed: int | None = None) -> dict:
        rng = random.Random(seed) if seed is not None else self._rng

        def _tx():
            db = SessionLocal()
            try:
                return generate_next_ball(db, match_id, rng=rng, auto_restart_demo=True)
            except Exception:
                db.rollback()
                raise
            finally:
                db.close()

        async with self._get_lock(match_id):
            ball_event, pred_events, completed_inn = await asyncio.to_thread(_tx)

        if ball_event.get("match_reset"):
            await self.ws_manager.publish(
                match_id,
                {"type": "match_reset", "match_id": match_id, "seq": ball_event["seq"]},
            )

        # Persist BEFORE broadcast is guaranteed because _tx committed above.
        await self.ws_manager.publish(match_id, ball_event)

        if pred_events:
            await self.ws_manager.publish(
                match_id,
                {"type": "leaderboard_update", "match_id": match_id, "scored": pred_events},
            )

        # Async AI commentary & innings summary never block WS delivery
        self.ai_worker.enqueue_commentary(ball_event)
        if completed_inn is not None:
            self.ai_worker.enqueue_innings_summary(match_id, completed_inn)

        return ball_event
