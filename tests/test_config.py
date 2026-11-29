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
