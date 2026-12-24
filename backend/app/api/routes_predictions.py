from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, get_optional_user
from app.models.entities import Match, User
from app.schemas.schemas import LeaderboardResponse, PredictionOut, PredictionRequest
from app.services.prediction_service import (
    get_leaderboard,
    get_user_predictions,
    submit_prediction,
)

router = APIRouter(prefix="/api/matches", tags=["predictions"])


@router.post("/{match_id}/predictions", response_model=PredictionOut, status_code=status.HTTP_201_CREATED)
def create_prediction(
    match_id: str,
    payload: PredictionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PredictionOut:
    return submit_prediction(db, match_id, current_user, payload)


@router.get("/{match_id}/predictions/me", response_model=list[PredictionOut])
def my_predictions(
    match_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PredictionOut]:
    match = db.query(Match).filter(Match.id == match_id).first()
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    return get_user_predictions(db, match_id, current_user.id)


@router.get("/{match_id}/leaderboard", response_model=LeaderboardResponse)
def match_leaderboard(
    match_id: str,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> LeaderboardResponse:
    match = db.query(Match).filter(Match.id == match_id).first()
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    return get_leaderboard(db, match_id, current_user.id if current_user else None)
