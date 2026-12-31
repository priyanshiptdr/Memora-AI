"""Application settings loaded strictly from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Look for .env in repo root (Memora AI/.env) or backend/.env
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ROOT_ENV = _BACKEND_DIR.parent / ".env"
_BACKEND_ENV = _BACKEND_DIR / ".env"


class Settings(BaseSettings):
    """Application configuration sourced exclusively from environment variables."""

    model_config = SettingsConfigDict(
        env_file=[str(_ROOT_ENV), str(_BACKEND_ENV)],
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    APP_NAME: str = "Memora AI"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"

    DATABASE_URL: SecretStr
    JWT_SECRET_KEY: SecretStr = Field(..., min_length=32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, ge=1, le=1440)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1, le=90)
    REFRESH_TOKEN_REMEMBER_DAYS: int = Field(default=30, ge=1, le=180)

    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # Phase 2+: Redis, Celery, and Document Storage
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"
    UPLOAD_DIR: str = "./storage/uploads"
    MAX_UPLOAD_SIZE_MB: int = Field(default=25, ge=1, le=100)
    TESSERACT_CMD: str = ""
    SOFFICE_CMD: str = ""

    # Phase 3+: AI Services & RAG (backend-only; never expose GEMINI_API_KEY to frontend)
    GEMINI_API_KEY: SecretStr = SecretStr("")
    GEMINI_CHAT_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    GEMINI_EMBEDDING_DIMENSION: int = Field(default=768, ge=128, le=3072)
    GEMINI_TIMEOUT_SECONDS: float = Field(default=30.0, ge=5.0, le=120.0)
    GEMINI_MAX_RETRIES: int = Field(default=3, ge=1, le=6)
    CHUNK_SIZE_CHARS: int = Field(default=1000, ge=200, le=4000)
    CHUNK_OVERLAP_CHARS: int = Field(default=180, ge=0, le=1000)
    RAG_TOP_K: int = Field(default=5, ge=1, le=20)
    RAG_SIMILARITY_THRESHOLD: float = Field(default=0.38, ge=0.0, le=1.0)
    AI_RATE_LIMIT_PER_MINUTE: int = Field(default=20, ge=1, le=300)
    MAP_REDUCE_CHAR_THRESHOLD: int = Field(default=18000, ge=4000, le=100000)
    MAP_REDUCE_BATCH_CHARS: int = Field(default=14000, ge=2000, le=50000)

    # Phase 6: Rule-based Analytics & Weak Topic Thresholds
    WEAK_TOPIC_MIN_ATTEMPTS: int = Field(default=3, ge=1, le=50)
    WEAK_TOPIC_ACCURACY_THRESHOLD: float = Field(default=60.0, ge=0.0, le=100.0)
    STRONG_TOPIC_ACCURACY_THRESHOLD: float = Field(default=80.0, ge=0.0, le=100.0)
    TOPIC_RECENCY_DECAY_DAYS: float = Field(default=14.0, ge=1.0, le=180.0)

    # Phase 9: Scikit-learn ML Models & Cold-Start Thresholds
    ML_MODEL_DIR: str = "ml_artifacts"
    ML_MIN_REAL_SAMPLES: int = Field(default=50, ge=10, le=10000)

    @property
    def resolved_ml_dir(self) -> Path:
        raw = Path(self.ML_MODEL_DIR)
        if raw.is_absolute():
            return raw.resolve()
        return (_BACKEND_DIR / raw).resolve()

    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def resolved_upload_dir(self) -> Path:
        raw = Path(self.UPLOAD_DIR)
        if raw.is_absolute():
            return raw.resolve()
        return (_BACKEND_DIR / raw).resolve()

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            origins = [item.strip() for item in value.split(",") if item.strip()]
        elif isinstance(value, list):
            origins = [str(item).strip() for item in value if str(item).strip()]
        else:
            raise ValueError("CORS_ORIGINS must be a comma-separated string or list.")

        if "*" in origins:
            raise ValueError("Wildcard '*' CORS origin is forbidden when credentials are enabled.")
        return origins

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def validate_jwt_secret(cls, value: SecretStr) -> SecretStr:
        secret = value.get_secret_value()
        if len(secret.strip()) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters long.")
        return value


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
