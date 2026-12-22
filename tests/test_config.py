from pathlib import Path

import pytest

from trail_conditions.config import Settings


def test_environment_overrides_dotenv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text("TRAIL_DATABASE_URL=local-value\n", encoding="utf-8")
    monkeypatch.setenv("TRAIL_DATABASE_URL", "environment-value")

    settings = Settings(_env_file=dotenv)

    assert settings.database_url is not None
    assert settings.database_url.get_secret_value() == "environment-value"
    assert "environment-value" not in repr(settings)


@pytest.mark.parametrize("origin", ["*", "http://hiking.example.com", "https://hiking.example.com/path"])
def test_production_rejects_unsafe_origins(origin: str) -> None:
    with pytest.raises(ValueError, match="exact origins"):
        Settings(
            environment="production", auth_allowed_origins=[origin],
            redis_url="redis://localhost", _env_file=None,
        )


def test_production_requires_rate_limit_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TRAIL_REDIS_URL", raising=False)
    with pytest.raises(ValueError, match="Production auth requires Redis"):
        Settings(environment="production", auth_allowed_origins=["https://hikes.example.com"], _env_file=None)
