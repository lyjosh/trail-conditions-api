"""Environment-based application settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TRAIL_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    environment: Literal["development", "production"] = "development"
    auth_session_ttl_seconds: int = Field(default=604800, ge=60, le=2592000)
    database_url: SecretStr | None = None
    redis_url: SecretStr | None = None
    weather_cache_ttl_seconds: int = Field(default=120, ge=1, le=600)
    forecast_cache_ttl_seconds: int = Field(default=600, ge=1, le=1800)
    rate_limit_requests: int = Field(default=60, ge=1, le=10000)
    rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    nws_user_agent: str = (
        "trail-conditions-api/0.1 (https://github.com/lyjosh/trail-conditions-api)"
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
