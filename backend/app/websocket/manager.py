import asyncio
import logging
from collections import defaultdict
from dataclasses import dataclass, field

from fastapi import WebSocket

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.entities import Ball
from app.services.scoring_service import ball_to_out
from app.websocket.pubsub import PubSubBroker

logger = logging.getLogger("krikbuzz.websocket.manager")
settings = get_settings()


@dataclass(eq=False)
class ClientConnection:
    websocket: WebSocket
    match_id: str
    replaying: bool = True
    max_sent_seq: int = 0
    pending_live: list[dict] = field(default_factory=list)
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class ConnectionManager:
    """
    Manages WebSocket clients with watermarked replay-then-live synchronization:

    1. Client registers with `replaying=True` BEFORE querying the DB.
    2. Any live `ball` events arriving during replay are appended to `pending_live`.
    3. Persisted balls with `seq > since` are sent strictly in ascending `seq` order,
       updating `max_sent_seq`.
    4. Under lock, `pending_live` is drained (strictly `seq > max_sent_seq` in ascending
       order), and `replaying` flips to `False`.
    5. Live events with `seq <= max_sent_seq` are ignored to guarantee zero duplicates.
    """

    def __init__(self):
        self._rooms: dict[str, set[ClientConnection]] = defaultdict(set)
        self._rooms_lock = asyncio.Lock()
        self.pubsub = PubSubBroker(redis_url=settings.REDIS_URL)

    async def start(self) -> None:
        await self.pubsub.start(self.broadcast_local)

    async def stop(self) -> None:
        await self.pubsub.stop()

    async def publish(self, match_id: str, event: dict) -> None:
        await self.pubsub.publish(match_id, event)

    async def connect_and_replay(self, websocket: WebSocket, match_id: str, since: int = 0) -> ClientConnection:
        await websocket.accept()
        since = max(0, since)
        client = ClientConnection(websocket=websocket, match_id=match_id, replaying=True, max_sent_seq=since)

        # Register BEFORE DB read so no live event emitted during replay is lost.
        async with self._rooms_lock:
            self._rooms[match_id].add(client)

        # Query persisted missed balls synchronously in a threadpool to avoid blocking event loop.
        missed_events = await asyncio.to_thread(self._fetch_replay_events, match_id, since)

        # Send replay events strictly in ascending sequence order.
        for ev in missed_events:
            await self._safe_send_ball(client, ev, is_replay=True)

        # Atomically drain buffered live events and flip to LIVE mode.
        try:
            async with client.send_lock:
                buffered_balls = sorted(
                    (e for e in client.pending_live if e.get("type") == "ball"),
                    key=lambda e: int(e.get("seq", 0)),
                )
                buffered_other = [e for e in client.pending_live if e.get("type") != "ball"]
                client.pending_live.clear()
                for ev in buffered_balls:
                    seq = int(ev.get("seq", 0))
                    if seq <= client.max_sent_seq:
                        continue
                    client.max_sent_seq = seq
                    await client.websocket.send_json(ev)
                for ev in buffered_other:
                    await client.websocket.send_json(ev)
                client.replaying = False
        except Exception:
            await self.disconnect(client)
            return client

        # Send sync-complete signal so frontend knows replay has caught up.
        try:
            async with client.send_lock:
                await client.websocket.send_json(
                    {
                        "type": "sync",
                        "match_id": match_id,
                        "replayed": len(missed_events),
                        "last_seq": client.max_sent_seq,
                    }
                )
        except Exception:
            await self.disconnect(client)

        return client

    @staticmethod
    def _fetch_replay_events(match_id: str, since: int) -> list[dict]:
        db = SessionLocal()
        try:
            balls = (
                db.query(Ball)
                .filter(Ball.match_id == match_id, Ball.seq > since)
                .order_by(Ball.seq.asc())
                .all()
            )
            events: list[dict] = []
            for b in balls:
                data = ball_to_out(b).model_dump(mode="json")
                data["type"] = "ball"
                events.append(data)
            return events
        finally:
            db.close()

    async def _safe_send_ball(self, client: ClientConnection, event: dict, is_replay: bool = False) -> bool:
        try:
            async with client.send_lock:
                seq = int(event.get("seq", 0))
                if seq <= client.max_sent_seq:
                    return True
                payload = dict(event)
                if is_replay:
                    payload["replayed"] = True
                await client.websocket.send_json(payload)
                client.max_sent_seq = seq
                return True
        except Exception:
            await self.disconnect(client)
            return False

    async def disconnect(self, client: ClientConnection) -> None:
        async with self._rooms_lock:
            room = self._rooms.get(client.match_id)
            if room and client in room:
                room.discard(client)
                if not room:
                    del self._rooms[client.match_id]

    async def broadcast_local(self, match_id: str, event: dict) -> None:
        async with self._rooms_lock:
            clients = list(self._rooms.get(match_id, ()))

        if not clients:
            return

        is_ball = event.get("type") == "ball"
        seq = int(event.get("seq", 0)) if is_ball else 0

        async def _deliver(client: ClientConnection) -> None:
            try:
                async with client.send_lock:
                    if client.replaying:
                        client.pending_live.append(event)
                        return
                    if is_ball:
                        if seq <= client.max_sent_seq:
                            return
                        client.max_sent_seq = seq
                    await client.websocket.send_json(event)
            except Exception:
                await self.disconnect(client)

        await asyncio.gather(*(_deliver(c) for c in clients), return_exceptions=True)

    def connection_count(self, match_id: str | None = None) -> int:
        if match_id is not None:
            return len(self._rooms.get(match_id, ()))
        return sum(len(s) for s in self._rooms.values())
