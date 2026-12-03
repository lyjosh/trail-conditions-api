"""Run Alembic migrations with the application's PostgreSQL settings."""

from alembic import context

from trail_conditions.config import get_settings
from trail_conditions.database import build_engine
from trail_conditions.models import Base


def include_name(name: str | None, type_: str, parent_names: dict[str, str | None]) -> bool:
    # PostGIS images can put extension schemas on the database search path.
    # Autogeneration owns the application's catalog tables.
    if type_ == "table":
        return parent_names["schema_qualified_table_name"] in Base.metadata.tables
    return True


def run_migrations_offline() -> None:
    context.configure(
        dialect_name="postgresql", target_metadata=Base.metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = build_engine(get_settings())
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection, target_metadata=Base.metadata, include_name=include_name
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
