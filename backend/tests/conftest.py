import os
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Ensure backend root is importable
BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# Configure isolated test database BEFORE importing app modules
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"
os.environ["SIMULATOR_ENABLED"] = "false"
os.environ["REDIS_URL"] = ""
os.environ["GEMINI_API_KEY"] = ""
os.environ["JWT_SECRET_KEY"] = "test-secret-key-krikbuzz-live-32-chars-minimum"
os.environ["ADMIN_EMAIL"] = "admin@krikbuzz.live"
os.environ["ADMIN_PASSWORD"] = "Admin@12345"

from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal, init_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.entities import (  # noqa: E402
    AICommentary,
    AuditLog,
    Ball,
    ChatMessage,
    Innings,
    InningsSummary,
    Match,
    Prediction,
    PredictionScore,
    User,
)
from app.services.auth_service import ensure_seed_admin  # noqa: E402
from app.services.chat_service import chat_rate_limiter  # noqa: E402
from app.simulator.engine import ensure_demo_match  # noqa: E402

get_settings.cache_clear()


@pytest.fixture(scope="session")
def app():
    application = create_app()
    return application


@pytest.fixture()
def client(app):
    # Reset mutable tables before each test for isolation
    init_db()
    db = SessionLocal()
    try:
        for model in (
            PredictionScore,
            Prediction,
            AICommentary,
            InningsSummary,
            Ball,
            ChatMessage,
            AuditLog,
            Innings,
            Match,
            User,
        ):
            db.query(model).delete()
        db.commit()
        settings = get_settings()
        ensure_seed_admin(db, settings.ADMIN_EMAIL, settings.ADMIN_PASSWORD, settings.ADMIN_NAME)
        ensure_demo_match(db)
    finally:
        db.close()
    chat_rate_limiter.reset()

    with TestClient(app) as tc:
        yield tc


@pytest.fixture()
def fan_auth(client: TestClient) -> dict:
    resp = client.post(
        "/api/auth/signup",
        json={"email": "fan1@example.com", "password": "securepassword", "name": "Fan One"},
    )
    assert resp.status_code == 201
    return resp.json()


@pytest.fixture()
def admin_auth(client: TestClient) -> dict:
    resp = client.post(
        "/api/auth/login",
        json={"email": "admin@krikbuzz.live", "password": "Admin@12345"},
    )
    assert resp.status_code == 200
    return resp.json()
