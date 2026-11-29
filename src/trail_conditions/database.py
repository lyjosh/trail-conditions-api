"""PostgreSQL engine configuration."""

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import ArgumentError

from trail_conditions.config import Settings


def build_engine(settings: Settings) -> Engine:
    if settings.database_url is None:
        raise RuntimeError("Set TRAIL_DATABASE_URL before accessing the database.")

    try:
        url = make_url(settings.database_url.get_secret_value())
    except (ArgumentError, ValueError):
        raise RuntimeError("TRAIL_DATABASE_URL is not a valid SQLAlchemy URL.") from None
    if url.drivername != "postgresql+psycopg":
        raise RuntimeError("TRAIL_DATABASE_URL must use the postgresql+psycopg driver.")

    return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 5})
