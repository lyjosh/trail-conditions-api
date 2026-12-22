"""PostgreSQL engine configuration."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session, sessionmaker

from trail_conditions.config import Settings, get_settings


class DatabaseConfigurationError(RuntimeError):
    """The application's database configuration is missing or invalid."""


def build_engine(settings: Settings) -> Engine:
    if settings.database_url is None:
        raise DatabaseConfigurationError("Set TRAIL_DATABASE_URL before accessing the database.")

    try:
        url = make_url(settings.database_url.get_secret_value())
    except (ArgumentError, ValueError):
        raise DatabaseConfigurationError("TRAIL_DATABASE_URL is not a valid SQLAlchemy URL.") from None
    if url.drivername != "postgresql+psycopg":
        raise DatabaseConfigurationError("TRAIL_DATABASE_URL must use the postgresql+psycopg driver.")

    return create_engine(url, pool_pre_ping=True, hide_parameters=True, connect_args={"connect_timeout": 5})


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=build_engine(get_settings()))


def get_session() -> Iterator[Session]:
    factory = get_session_factory()
    with factory() as session:
        yield session
