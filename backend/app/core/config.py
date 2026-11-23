from __future__ import annotations

from typing import Optional

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Visual Recipe Assistant"
    DEBUG: bool = True
    DATABASE_URL: str = "postgresql+psycopg://postgres:change_me@localhost:5432/recipe_db"
    REDIS_URL: str = "redis://localhost:6379/0"
    TEST_DATABASE_URL: Optional[str] = None
    YOLO_MODEL_PATH: str = "datasets/ingredients/models/best.pt"
    YOLO_DATA_CONFIG: str = "datasets/ingredients/data.yaml"
    YOLO_CONFIDENCE_THRESHOLD: float = 0.35
    YOLO_IOU_THRESHOLD: float = 0.45
    OPENAI_VISION_MODEL: str = "gpt-5.4-mini"
    GEMINI_VISION_MODEL: str = "gemini-3.8-flash"
    VISION_REQUEST_TIMEOUT_SECONDS: float = 25.0
    IMAGE_RETENTION_DAYS: int = 30
    UPLOAD_RATE_LIMIT_PER_MINUTE: int = 10
    AI_PROVIDER: str = "none"
    OPENAI_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    LLM_PROVIDER: str = "gemini"
    GEMINI_MODEL: str = "gemini-3.8-flash"
    OPENAI_MODEL: str = "gpt-5.4-mini"
    LLM_TEMPERATURE: float = Field(default=0.3, ge=0, le=2)
    LLM_REQUEST_TIMEOUT_SECONDS: float = Field(default=110.0, gt=0, le=300)
    LLM_MAX_RETRIES: int = Field(default=1, ge=0, le=3)
    UPLOAD_DIR: str = "uploads"
    MAX_IMAGE_SIZE_MB: int = 10
    ADMIN_API_KEY: str = ""
    RECIPE_EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    RECIPE_EMBEDDING_REVISION: str = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
    RECIPE_EMBEDDING_LOCAL_ONLY: bool = True
    RECIPE_EMBEDDING_BATCH_SIZE: int = 64
    RECOMMENDATION_COVERAGE_WEIGHT: float = Field(default=0.50, ge=0)
    RECOMMENDATION_SEMANTIC_WEIGHT: float = Field(default=0.20, ge=0)
    RECOMMENDATION_PREFERENCE_WEIGHT: float = Field(default=0.15, ge=0)
    RECOMMENDATION_TIME_WEIGHT: float = Field(default=0.15, ge=0)
    RECOMMENDATION_MIN_INGREDIENT_COVERAGE: float = Field(default=0.0, ge=0, le=1)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
