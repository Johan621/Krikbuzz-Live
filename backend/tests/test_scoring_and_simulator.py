from app.core.database import SessionLocal
from app.models.entities import Ball, Innings
from app.services.scoring_service import calc_run_rate, compute_innings_state, format_overs
from app.simulator.engine import generate_next_ball


def test_illegal_delivery_does_not_increment_legal_balls(client):
    db = SessionLocal()
    try:
        inn = db.query(Innings).filter(Innings.match_id == "demo", Innings.innings_number == 1).first()
        balls = [
            Ball(
                id="b1", match_id="demo", seq=1, innings=1, over_number=1, ball_number=1,
                total_runs=4, bat_runs=4, extra_runs=0, extra_type=None,
                is_legal=True, is_wicket=False, striker="A", non_striker="B", bowler="X", event_code="4",
            ),
            Ball(
                id="b2", match_id="demo", seq=2, innings=1, over_number=1, ball_number=2,
                total_runs=1, bat_runs=0, extra_runs=1, extra_type="wide",
                is_legal=False, is_wicket=False, striker="A", non_striker="B", bowler="X", event_code="Wd",
            ),
            Ball(
                id="b3", match_id="demo", seq=3, innings=1, over_number=1, ball_number=2,
                total_runs=5, bat_runs=4, extra_runs=1, extra_type="noball",
                is_legal=False, is_wicket=False, striker="A", non_striker="B", bowler="X", event_code="Nb+4",
            ),
            Ball(
                id="b4", match_id="demo", seq=4, innings=1, over_number=1, ball_number=2,
                total_runs=0, bat_runs=0, extra_runs=0, extra_type=None,
                is_legal=True, is_wicket=True, wicket_type="bowled", dismissed_player="A",
                striker="A", non_striker="B", bowler="X", event_code="W",
            ),
        ]
        state = compute_innings_state(inn, balls, max_overs=20)
        assert state.runs == 10
        assert state.extras == 2
        assert state.legal_balls == 2
        assert state.overs == "0.2"
        assert state.wickets == 1
        assert state.run_rate == calc_run_rate(10, 2)
        assert format_overs(7) == "1.1"
        batter_a = next(b for b in state.batters if b.name == "A")
        assert batter_a.runs == 8
        assert batter_a.fours == 2
        assert batter_a.balls == 3  # wide skipped, no-ball counted, wicket counted
        assert batter_a.is_out is True
    finally:
        db.close()


def test_deterministic_simulator_monotonic_seq(client):
    db = SessionLocal()
    try:
        seqs = []
        for i in range(12):
            ev, _, _ = generate_next_ball(db, "demo", seed=100 + i)
            seqs.append(ev["seq"])
        assert seqs == list(range(1, 13))

        # Verify DB matches summary API
        detail = client.get("/api/matches/demo").json()
        db_runs = sum(b.total_runs for b in db.query(Ball).filter(Ball.match_id == "demo").all())
        assert detail["current_state"]["runs"] == db_runs
        assert detail["last_seq"] == 12
    finally:
        db.close()
