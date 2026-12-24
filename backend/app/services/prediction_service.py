from fastapi import HTTPException, status
from sqlalchemy import case, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import Innings, Match, Prediction, PredictionScore, User
from app.schemas.schemas import (
    LeaderboardEntry,
    LeaderboardResponse,
    PredictionOut,
    PredictionRequest,
)

BUCKET_ORDER = ["0-5", "6-10", "11+"]
settings = get_settings()


def runs_to_bucket(runs: int) -> str:
    if runs <= 5:
        return "0-5"
    if runs <= 10:
        return "6-10"
    return "11+"


def calculate_points(predicted_bucket: str, actual_runs: int) -> tuple[int, str, bool]:
    actual_bucket = runs_to_bucket(actual_runs)
    p_idx = BUCKET_ORDER.index(predicted_bucket)
    a_idx = BUCKET_ORDER.index(actual_bucket)
    diff = abs(p_idx - a_idx)
    if diff == 0:
        return 10, actual_bucket, True
    if diff == 1:
        return 3, actual_bucket, False
    return 0, actual_bucket, False


def _prediction_to_out(p: Prediction) -> PredictionOut:
    score = p.score
    return PredictionOut(
        id=p.id,
        match_id=p.match_id,
        user_id=p.user_id,
        innings=p.innings,
        over=p.over_number,
        bucket=p.bucket,
        status=p.status,
        actual_runs=score.actual_runs if score else None,
        actual_bucket=score.actual_bucket if score else None,
        points=score.points if score else None,
        is_exact=score.is_exact if score else None,
        created_at=p.created_at,
    )


def submit_prediction(
    db: Session,
    match_id: str,
    user: User,
    payload: PredictionRequest,
) -> PredictionOut:
    match = db.query(Match).filter(Match.id == match_id).first()
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")

    if payload.over > match.max_overs:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Over must be between 1 and {match.max_overs}",
        )

    # Check if the target over has already started or innings already finished
    inn_query = db.query(Innings).filter(
        Innings.match_id == match_id, Innings.innings_number == payload.innings
    )
    if not settings.is_sqlite:
        inn_query = inn_query.with_for_update()
    innings_row = inn_query.first()
    if innings_row:
        if innings_row.status == "completed":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Predictions are locked because this innings has completed",
            )
        completed_overs = innings_row.legal_balls // 6
        current_in_progress_over = completed_overs + 1
        # Lock strictly when the over starts (over <= current_in_progress_over when any ball bowled in it,
        # or strictly any over that has started — i.e., over <= completed_overs is finished,
        # and if legal_balls % 6 > 0 then current_in_progress_over has already started!)
        if payload.over <= completed_overs:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Predictions are locked: over {payload.over} has already completed",
            )
        if payload.over == current_in_progress_over and (innings_row.legal_balls % 6) > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Predictions are locked: over {payload.over} has already started",
            )
    elif payload.innings < match.current_innings:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Predictions are locked for completed innings",
        )

    prediction = Prediction(
        match_id=match_id,
        user_id=user.id,
        innings=payload.innings,
        over_number=payload.over,
        bucket=payload.bucket,
        status="submitted",
    )
    db.add(prediction)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"You have already submitted a prediction for innings {payload.innings}, over {payload.over}",
        )
    db.refresh(prediction)
    return _prediction_to_out(prediction)


def lock_over_predictions(db: Session, match_id: str, innings: int, over_number: int) -> int:
    """Automatically lock open predictions as soon as the over starts."""
    updated = (
        db.query(Prediction)
        .filter(
            Prediction.match_id == match_id,
            Prediction.innings == innings,
            Prediction.over_number == over_number,
            Prediction.status == "submitted",
        )
        .update({"status": "locked"}, synchronize_session=False)
    )
    return updated


def score_over_predictions(
    db: Session,
    match_id: str,
    innings: int,
    over_number: int,
    actual_runs: int,
) -> list[dict]:
    """Score all unscored predictions for a completed over inside the caller's transaction."""
    predictions = (
        db.query(Prediction)
        .filter(
            Prediction.match_id == match_id,
            Prediction.innings == innings,
            Prediction.over_number == over_number,
            Prediction.status != "scored",
        )
        .all()
    )
    results = []
    for pred in predictions:
        existing_score = (
            db.query(PredictionScore)
            .filter(PredictionScore.prediction_id == pred.id)
            .first()
        )
        if existing_score:
            continue
        points, actual_bucket, is_exact = calculate_points(pred.bucket, actual_runs)
        score = PredictionScore(
            prediction_id=pred.id,
            match_id=match_id,
            user_id=pred.user_id,
            actual_runs=actual_runs,
            actual_bucket=actual_bucket,
            points=points,
            is_exact=is_exact,
        )
        pred.status = "scored"
        db.add(score)
        results.append(
            {
                "prediction_id": pred.id,
                "user_id": pred.user_id,
                "innings": innings,
                "over": over_number,
                "bucket": pred.bucket,
                "actual_runs": actual_runs,
                "actual_bucket": actual_bucket,
                "points": points,
                "is_exact": is_exact,
            }
        )
    return results


def get_user_predictions(db: Session, match_id: str, user_id: str) -> list[PredictionOut]:
    rows = (
        db.query(Prediction)
        .filter(Prediction.match_id == match_id, Prediction.user_id == user_id)
        .order_by(Prediction.innings.desc(), Prediction.over_number.desc(), Prediction.created_at.desc())
        .all()
    )
    return [_prediction_to_out(p) for p in rows]


def get_leaderboard(
    db: Session,
    match_id: str,
    current_user_id: str | None = None,
    limit: int = 50,
) -> LeaderboardResponse:
    rows = (
        db.query(
            User.id.label("user_id"),
            User.name.label("username"),
            func.coalesce(func.sum(PredictionScore.points), 0).label("total_points"),
            func.count(PredictionScore.id).label("total_predictions"),
            func.coalesce(
                func.sum(case((PredictionScore.is_exact.is_(True), 1), else_=0)),
                0,
            ).label("correct_predictions"),
        )
        .join(PredictionScore, PredictionScore.user_id == User.id)
        .filter(PredictionScore.match_id == match_id)
        .group_by(User.id, User.name)
        .order_by(
            func.sum(PredictionScore.points).desc(),
            func.sum(case((PredictionScore.is_exact.is_(True), 1), else_=0)).desc(),
            User.name.asc(),
        )
        .all()
    )

    entries: list[LeaderboardEntry] = []
    current_rank = None
    current_points = 0
    for idx, r in enumerate(rows, start=1):
        is_me = current_user_id is not None and r.user_id == current_user_id
        total_pts = int(r.total_points or 0)
        if is_me:
            current_rank = idx
            current_points = total_pts
        if idx <= limit:
            entries.append(
                LeaderboardEntry(
                    rank=idx,
                    user_id=r.user_id,
                    username=r.username,
                    total_points=total_pts,
                    correct_predictions=int(r.correct_predictions or 0),
                    total_predictions=int(r.total_predictions or 0),
                    is_current_user=is_me,
                )
            )

    return LeaderboardResponse(
        leaderboard=entries,
        current_user_rank=current_rank,
        current_user_points=current_points,
    )
