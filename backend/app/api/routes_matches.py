import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin
from app.models.entities import Ball, InningsSummary, Match, User
from app.schemas.schemas import (
    BallsResponse,
    InningsSummaryOut,
    MatchDetailOut,
    MatchSummaryOut,
    SimulateRequest,
)
from app.services.audit_service import log_audit
from app.services.scoring_service import ball_to_out, build_match_detail, build_match_summary

router = APIRouter(prefix="/api/matches", tags=["matches"])


@router.get("", response_model=list[MatchSummaryOut])
def list_matches(db: Session = Depends(get_db)) -> list[MatchSummaryOut]:
    matches = db.query(Match).order_by(Match.created_at.asc()).all()
    return [build_match_summary(db, m) for m in matches]


@router.get("/{match_id}", response_model=MatchDetailOut)
def get_match(match_id: str, db: Session = Depends(get_db)) -> MatchDetailOut:
    match = db.query(Match).filter(Match.id == match_id).first()
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    return build_match_detail(db, match)


@router.get("/{match_id}/balls", response_model=BallsResponse)
def get_match_balls(
    match_id: str,
    since: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=2000),
    db: Session = Depends(get_db),
) -> BallsResponse:
    match = db.query(Match).filter(Match.id == match_id).first()
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    balls = (
        db.query(Ball)
        .filter(Ball.match_id == match_id, Ball.seq > since)
        .order_by(Ball.seq.asc())
        .limit(limit)
        .all()
    )
    return BallsResponse(balls=[ball_to_out(b) for b in balls])


@router.get("/{match_id}/summary", response_model=list[InningsSummaryOut])
def get_innings_summaries(match_id: str, db: Session = Depends(get_db)) -> list[InningsSummaryOut]:
    rows = (
        db.query(InningsSummary)
        .filter(InningsSummary.match_id == match_id)
        .order_by(InningsSummary.innings_number.asc())
        .all()
    )
    return [
        InningsSummaryOut(
            innings_number=r.innings_number,
            highlights=json.loads(r.highlights_json),
            best_batting=r.best_batting,
            best_bowling=r.best_bowling,
            turning_points=r.turning_points,
            provider=r.provider,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/{match_id}/simulate")
async def simulate_balls(
    match_id: str,
    request: Request,
    payload: SimulateRequest | None = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    match = db.query(Match).filter(Match.id == match_id).first()
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")

    req = payload or SimulateRequest()
    simulator = request.app.state.simulator
    generated: list[dict] = []
    for i in range(req.count):
        step_seed = (req.seed + i) if req.seed is not None else None
        event = await simulator.step(match_id, seed=step_seed)
        generated.append(event)

    log_audit(
        db,
        action="match.simulate",
        user_id=admin.id,
        match_id=match_id,
        details=f"count={req.count} seed={req.seed}",
    )
    db.commit()
    return {"match_id": match_id, "count": len(generated), "balls": generated}
