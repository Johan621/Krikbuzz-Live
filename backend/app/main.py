import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.ai.service import AIService
from app.ai.worker import AIWorker
from app.api import (
    routes_ai,
    routes_auth,
    routes_chat,
    routes_health,
    routes_matches,
    routes_predictions,
    routes_ws,
)
from app.core.config import get_settings
from app.core.database import SessionLocal, init_db
from app.core.logging import configure_logging
from app.middleware.error_handler import RequestContextMiddleware, register_exception_handlers
from app.services.auth_service import ensure_seed_admin
from app.simulator.engine import BallSimulator, ensure_demo_match
from app.websocket.manager import ConnectionManager

settings = get_settings()
configure_logging(settings.LOG_LEVEL)
logger = logging.getLogger("krikbuzz.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        ensure_seed_admin(db, settings.ADMIN_EMAIL, settings.ADMIN_PASSWORD, settings.ADMIN_NAME)
        ensure_demo_match(db)
    finally:
        db.close()

    ws_manager = ConnectionManager()
    ai_service = AIService()
    ai_worker = AIWorker(ai_service=ai_service, ws_manager=ws_manager)
    simulator = BallSimulator(ws_manager=ws_manager, ai_worker=ai_worker)

    app.state.ws_manager = ws_manager
    app.state.ai_service = ai_service
    app.state.ai_worker = ai_worker
    app.state.simulator = simulator

    await ws_manager.start()
    ai_worker.start()
    simulator.start()

    logger.info(
        "Krikbuzz Live started (db=%s, pubsub=%s, ai=%s, sim=%s)",
        "sqlite" if settings.is_sqlite else "postgres",
        ws_manager.pubsub.mode,
        ai_service.provider.name,
        settings.SIMULATOR_ENABLED,
    )
    try:
        yield
    finally:
        await simulator.stop()
        await ai_worker.stop()
        await ws_manager.stop()
        logger.info("Krikbuzz Live stopped")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Krikbuzz Live API",
        version="1.0.0",
        description="Real-time AI-powered cricket match centre backend.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    app.include_router(routes_health.router)
    app.include_router(routes_auth.router)
    app.include_router(routes_matches.router)
    app.include_router(routes_predictions.router)
    app.include_router(routes_chat.router)
    app.include_router(routes_ai.router)
    app.include_router(routes_ws.router)
    return app


app = create_app()
