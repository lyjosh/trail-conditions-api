"""Environment-based application settings."""

from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TRAIL_", env_file=".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True
    )

    environment: Literal["development", "production"] = "development"
    auth_session_ttl_seconds: int = Field(default=604800, ge=60, le=2592000)
    auth_allowed_origins: list[str] = Field(default_factory=lambda: [
        "http://127.0.0.1:8000", "http://localhost:8000",
        "http://127.0.0.1:5173", "http://localhost:5173",
    ])
    auth_rate_limit_requests: int = Field(default=12, ge=1, le=1000)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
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


    @model_validator(mode="after")
    def validate_auth_security(self) -> "Settings":
        production = self.environment == "production"
        if production and (self.redis_url is None or not self.auth_allowed_origins):
            raise ValueError("Production auth requires Redis and an explicit HTTPS origin list")
        for origin in self.auth_allowed_origins:
            try:
                parsed = urlsplit(origin)
                port = parsed.port
            except ValueError:
                raise ValueError("TRAIL_AUTH_ALLOWED_ORIGINS must contain valid origins") from None
            if (
                parsed.scheme not in ({"https"} if production else {"http", "https"})
                or not parsed.hostname
                or parsed.username is not None
                or port == 0
                or origin != f"{parsed.scheme}://{parsed.netloc}"
                or any(char.isspace() for char in origin)
                or any(char in parsed.netloc for char in "*\\%")
            ):
                raise ValueError("TRAIL_AUTH_ALLOWED_ORIGINS must contain exact origins")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
