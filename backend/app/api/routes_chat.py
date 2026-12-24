from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.entities import Match, User
from app.schemas.schemas import ChatHistoryResponse, ChatMessageOut, ChatMessageRequest
from app.services.chat_service import get_chat_history, post_chat_message

router = APIRouter(prefix="/api/matches", tags=["chat"])


@router.get("/{match_id}/chat", response_model=ChatHistoryResponse)
def list_chat_messages(match_id: str, db: Session = Depends(get_db)) -> ChatHistoryResponse:
    match = db.query(Match).filter(Match.id == match_id).first()
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    return ChatHistoryResponse(messages=get_chat_history(db, match_id))


@router.post("/{match_id}/chat", response_model=ChatMessageOut, status_code=status.HTTP_201_CREATED)
async def send_chat_message(
    match_id: str,
    payload: ChatMessageRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatMessageOut:
    ai_service = request.app.state.ai_service
    ws_manager = request.app.state.ws_manager
    redis_client = ws_manager.pubsub.redis_client
    msg = await post_chat_message(
        db, match_id, current_user, payload.text, ai_service, redis_client=redis_client
    )

    await ws_manager.publish(
        match_id,
        {
            "type": "chat",
            **msg.model_dump(mode="json"),
        },
    )
    return msg
