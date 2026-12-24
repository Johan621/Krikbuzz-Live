import asyncio
import json
import logging

from app.ai.service import AIService
from app.core.database import SessionLocal
from app.models.entities import AICommentary, Ball, Innings, InningsSummary
from app.websocket.manager import ConnectionManager

logger = logging.getLogger("krikbuzz.ai.worker")


class AIWorker:
    """Background async worker so LLM latency never blocks delivery persistence or WS broadcasts."""

    def __init__(self, ai_service: AIService, ws_manager: ConnectionManager):
        self.ai_service = ai_service
        self.ws_manager = ws_manager
        self._queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=1000)
        self._task: asyncio.Task | None = None
        self._running = False

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._run_loop(), name="ai-commentary-worker")
        logger.info("AI background worker started (provider=%s)", self.ai_service.provider.name)

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    def enqueue_commentary(self, ball_payload: dict) -> None:
        try:
            self._queue.put_nowait({"kind": "commentary", "ball": ball_payload})
        except asyncio.QueueFull:
            logger.warning("AI commentary queue full; dropping seq=%s", ball_payload.get("seq"))

    def enqueue_innings_summary(self, match_id: str, innings_number: int) -> None:
        try:
            self._queue.put_nowait({"kind": "summary", "match_id": match_id, "innings": innings_number})
        except asyncio.QueueFull:
            logger.warning("AI summary queue full for %s innings %s", match_id, innings_number)

    async def _run_loop(self) -> None:
        while self._running:
            try:
                job = await self._queue.get()
                if job["kind"] == "commentary":
                    await self._process_commentary(job["ball"])
                elif job["kind"] == "summary":
                    await self._process_summary(job["match_id"], job["innings"])
                self._queue.task_done()
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("AI worker error")

    async def _process_commentary(self, ball_payload: dict) -> None:
        result = await self.ai_service.generate_commentary(ball_payload)
        db = SessionLocal()
        try:
            ball = db.query(Ball).filter(Ball.id == ball_payload["id"]).first()
            if not ball:
                return
            ball.commentary = result.text
            existing = db.query(AICommentary).filter(AICommentary.ball_id == ball.id).first()
            if not existing:
                db.add(
                    AICommentary(
                        ball_id=ball.id,
                        match_id=ball.match_id,
                        seq=ball.seq,
                        text=result.text,
                        provider=result.provider,
                        status="completed",
                    )
                )
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

        await self.ws_manager.publish(
            ball_payload["match_id"],
            {
                "type": "commentary",
                "match_id": ball_payload["match_id"],
                "ball_id": ball_payload["id"],
                "seq": ball_payload["seq"],
                "commentary": result.text,
                "provider": result.provider,
            },
        )

    async def _process_summary(self, match_id: str, innings_number: int) -> None:
        db = SessionLocal()
        try:
            inn = (
                db.query(Innings)
                .filter(Innings.match_id == match_id, Innings.innings_number == innings_number)
                .first()
            )
            if not inn:
                return
            existing = db.query(InningsSummary).filter(InningsSummary.innings_id == inn.id).first()
            if existing:
                return
            summary = await self.ai_service.generate_innings_summary(db, match_id, innings_number)
            if not summary:
                return
            record = InningsSummary(
                innings_id=inn.id,
                match_id=match_id,
                innings_number=innings_number,
                highlights_json=json.dumps(summary.highlights),
                best_batting=summary.best_batting,
                best_bowling=summary.best_bowling,
                turning_points=summary.turning_points,
                provider=summary.provider,
            )
            db.add(record)
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

        await self.ws_manager.publish(
            match_id,
            {
                "type": "innings_summary",
                "match_id": match_id,
                "innings_number": innings_number,
            },
        )
