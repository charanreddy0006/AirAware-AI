"""Application settings loaded safely from environment variables."""

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _default_app_env() -> str:
    """Default to production on Render while keeping local runs in development."""
    return "production" if os.getenv("RENDER", "").strip().lower() == "true" else "development"


class Settings(BaseSettings):
    """Runtime configuration for the AirAware AI FastAPI backend."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / "backend" / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "AirAware AI"
    APP_ENV: str = Field(default_factory=_default_app_env)
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False

    @field_validator("DEBUG", mode="before")
    @classmethod
    def parse_debug(cls, value: object) -> bool:
        """Accept common deployment labels without failing settings initialization."""
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"1", "true", "yes", "on", "debug", "development"}:
                return True
            if normalized in {"0", "false", "no", "off", "release", "production", "prod", ""}:
                return False
        return bool(value)

    BACKEND_HOST: str = "127.0.0.1"
    BACKEND_PORT: int = 8000
    CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # Google AI Studio free-tier key (never expose to frontend)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"

    # Open-Meteo endpoints (free, no API key required)
    OPEN_METEO_AIR_QUALITY_URL: str = "https://air-quality-api.open-meteo.com/v1/air-quality"
    OPEN_METEO_WEATHER_URL: str = "https://api.open-meteo.com/v1/forecast"
    OPEN_METEO_GEOCODING_URL: str = "https://geocoding-api.open-meteo.com/v1/search"
    HTTP_TIMEOUT_SECONDS: float = 10.0
    OPEN_METEO_429_COOLDOWN_SECONDS: int = Field(default=180, ge=120, le=300)

    # Caching and rate limiting
    TELEMETRY_CACHE_TTL_SECONDS: int = 900
    AI_CACHE_TTL_SECONDS: int = 1800
    AI_RATE_LIMIT: str = "15/minute"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        """Support comma-separated strings or JSON lists from .env."""
        if isinstance(value, str):
            normalized = value.strip()
            if normalized.startswith("["):
                try:
                    decoded = json.loads(normalized)
                except json.JSONDecodeError:
                    decoded = None
                if isinstance(decoded, list):
                    value = decoded
            if isinstance(value, str):
                return [
                    origin.strip().rstrip("/")
                    for origin in value.split(",")
                    if origin.strip()
                ]
        if isinstance(value, list):
            return [str(origin).strip().rstrip("/") for origin in value if str(origin).strip()]
        return ["http://localhost:5173", "http://127.0.0.1:5173"]

    @property
    def gemini_configured(self) -> bool:
        """Return True when a non-empty Gemini API key is present."""
        return bool(self.GEMINI_API_KEY.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
