from functools import lru_cache
from typing import List

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_JWT_SECRET = "dev-insecure-secret-change-in-production-min-32-chars"
_DEFAULT_ADMIN_PASSWORD = "Admin@12345"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    APP_NAME: str = "Krikbuzz Live"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Database (PostgreSQL in production/Docker, SQLite fallback locally)
    DATABASE_URL: str = "sqlite:///./krikbuzz.db"

    # Redis (optional locally; falls back to in-memory pub/sub)
    REDIS_URL: str = ""

    # Auth / Security
    JWT_SECRET_KEY: str = _DEFAULT_JWT_SECRET
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24

    # Seeded Admin (override in production via env vars)
    ADMIN_EMAIL: str = "admin@krikbuzz.live"
    ADMIN_PASSWORD: str = _DEFAULT_ADMIN_PASSWORD
    ADMIN_NAME: str = "Krikbuzz Admin"

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> "Settings":
        if self.ENVIRONMENT.lower() == "production":
            if self.JWT_SECRET_KEY == _DEFAULT_JWT_SECRET or len(self.JWT_SECRET_KEY) < 32:
                raise ValueError("Production requires a unique JWT_SECRET_KEY of at least 32 characters")
            if self.ADMIN_PASSWORD == _DEFAULT_ADMIN_PASSWORD:
                raise ValueError("Production cannot use the default ADMIN_PASSWORD")
        return self

    # CORS
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Simulator
    SIMULATOR_ENABLED: bool = True
    SIMULATOR_INTERVAL_SECONDS: float = 2.8
    SIMULATOR_SEED: int | None = None
    DEMO_MATCH_ID: str = "demo"

    # AI (Gemini primary, pluggable abstraction, graceful fallback)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"
    AI_TIMEOUT_SECONDS: float = 8.0
    AI_PROVIDER: str = "gemini"

    # Chat Rate Limit
    CHAT_RATE_LIMIT_MAX_MESSAGES: int = 5
    CHAT_RATE_LIMIT_WINDOW_SECONDS: int = 10

    # WebSocket
    WS_HEARTBEAT_INTERVAL_SECONDS: float = 20.0

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
