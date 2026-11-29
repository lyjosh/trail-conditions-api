from pydantic import SecretStr
import pytest

from trail_conditions.config import Settings
from trail_conditions.database import build_engine


@pytest.mark.parametrize("value", [None, "sqlite://", "not-a-database-url"])
def test_invalid_database_configuration(value: str | None) -> None:
    url = SecretStr(value) if value is not None else None

    with pytest.raises(RuntimeError, match="TRAIL_DATABASE_URL"):
        build_engine(Settings(database_url=url, _env_file=None))


def test_postgresql_engine_initializes_without_connecting() -> None:
    url = SecretStr("postgresql+psycopg://tester@localhost/trails")
    engine = build_engine(Settings(database_url=url, _env_file=None))
    try:
        assert engine.dialect.driver == "psycopg"
    finally:
        engine.dispose()
