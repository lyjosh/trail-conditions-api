import pytest
from pydantic import SecretStr
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from trail_conditions import database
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


def test_session_rolls_back_uncommitted_work(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = create_engine("sqlite://")
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(database, "get_session_factory", lambda: factory)
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE example (id INTEGER)"))
        with pytest.raises(LookupError, match="request failed"):
            dependency = database.get_session()
            session = next(dependency)
            session.execute(text("INSERT INTO example VALUES (1)"))
            dependency.throw(LookupError("request failed"))
        with factory() as another_session:
            assert another_session.execute(text("SELECT COUNT(*) FROM example")).scalar_one() == 0
    finally:
        engine.dispose()
