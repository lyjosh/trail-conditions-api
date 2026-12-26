"""Run Alembic migrations with the application's PostgreSQL settings."""

from alembic import context

from trail_conditions.accounts import models as account_models  # noqa: F401
from trail_conditions.catalog import models as catalog_models
from trail_conditions.config import get_settings
from trail_conditions.database import build_engine

from trail_conditions.trips import models as trip_models  # noqa: F401

target_metadata = catalog_models.Base.metadata


def include_name(name: str | None, type_: str, parent_names: dict[str, str | None]) -> bool:
    # PostGIS images can put extension schemas on the database search path.
    # Autogeneration owns the application's tables.
    if type_ == "table":
        return parent_names["schema_qualified_table_name"] in target_metadata.tables
    return True


def run_migrations_offline() -> None:
    context.configure(
        dialect_name="postgresql", target_metadata=target_metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = build_engine(get_settings())
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection, target_metadata=target_metadata, include_name=include_name
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
