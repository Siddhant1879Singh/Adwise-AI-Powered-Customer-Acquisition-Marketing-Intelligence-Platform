from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "AdWise"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    API_V1_PREFIX: str = "/api/v1"

    SECRET_KEY: str = "dev-only-secret-change-in-production-32chars"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    DATABASE_URL: str = "sqlite:///./storage/adwise.db"
    REDIS_URL: Optional[str] = None

    MAX_UPLOAD_SIZE_MB: int = 25
    UPLOAD_STORAGE_DIR: str = "./storage/uploads"
    MODEL_STORAGE_DIR: str = "./storage/models"

    MLFLOW_ENABLED: bool = False
    MLFLOW_TRACKING_URI: str = "./storage/mlruns"

    LLM_MODEL: str = "gpt-4o-mini"
    LLM_TEMPERATURE: float = 0.2
    LLM_MAX_TOKENS: int = 1500
    OPENAI_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    AZURE_API_KEY: Optional[str] = None
    GROQ_API_KEY: Optional[str] = None
    LITELLM_API_KEY: Optional[str] = None
    OLLAMA_API_BASE: Optional[str] = None

    AI_RATE_LIMIT_PER_MINUTE: int = 20

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def llm_configured(self) -> bool:
        return any(
            bool(v)
            for v in [
                self.OPENAI_API_KEY,
                self.ANTHROPIC_API_KEY,
                self.GEMINI_API_KEY,
                self.AZURE_API_KEY,
                self.GROQ_API_KEY,
                self.LITELLM_API_KEY,
                self.OLLAMA_API_BASE,
            ]
        )

    def ensure_dirs(self) -> None:
        Path(self.UPLOAD_STORAGE_DIR).mkdir(parents=True, exist_ok=True)
        Path(self.MODEL_STORAGE_DIR).mkdir(parents=True, exist_ok=True)
        if self.DATABASE_URL.startswith("sqlite:///"):
            db_path = Path(self.DATABASE_URL.replace("sqlite:///", "", 1))
            if str(db_path) != ":memory:":
                db_path.parent.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
