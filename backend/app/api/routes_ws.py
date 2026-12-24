import asyncio
import json
import logging

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

logger = logging.getLogger("krikbuzz.websocket.route")
router = APIRouter(tags=["websocket"])


@router.websocket("/ws")
async def match_websocket(
    websocket: WebSocket,
    matchId: str = Query(default="demo"),
    since: int = Query(default=0, ge=0),
) -> None:
    ws_manager = websocket.app.state.ws_manager
    client = await ws_manager.connect_and_replay(websocket, match_id=matchId, since=since)

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
                if msg.get("type") == "ping":
                    async with client.send_lock:
                        await websocket.send_json({"type": "pong"})
            except (json.JSONDecodeError, TypeError):
                if raw.strip().lower() == "ping":
                    async with client.send_lock:
                        await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    except asyncio.CancelledError:
        pass
    except Exception:
        logger.debug("WebSocket error for match=%s", matchId, exc_info=True)
    finally:
        await ws_manager.disconnect(client)
