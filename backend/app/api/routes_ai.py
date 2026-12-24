from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.entities import Match
from app.schemas.schemas import AskRequest, AskResponse

router = APIRouter(prefix="/api/matches", tags=["ai"])


@router.post("/{match_id}/ask", response_model=AskResponse)
async def ask_the_match(
    match_id: str,
    payload: AskRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AskResponse:
    match = db.query(Match).filter(Match.id == match_id).first()
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    ai_service = request.app.state.ai_service
    result = await ai_service.ask_the_match(db, match_id, payload.question)
    return AskResponse(
        answer=result.answer,
        grounded=result.grounded,
        provider=result.provider,
        facts_used=result.facts_used,
    )
