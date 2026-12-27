"""Persistent trail catalog models."""

from typing import Any

from sqlalchemy import CheckConstraint, Computed, Index, SQLColumnExpression, String, func, literal_column
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.sql.functions import Function


class Base(DeclarativeBase):
    pass


class Trail(Base):
    __tablename__ = "trails"
    __table_args__ = (
        CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_trails_latitude"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_trails_longitude"),
        CheckConstraint("distance_km > 0", name="ck_trails_positive_distance"),
        CheckConstraint("elevation_gain_m >= 0", name="ck_trails_elevation_gain"),
    )

    slug: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    region: Mapped[str] = mapped_column(String(120))
    latitude: Mapped[float]
    longitude: Mapped[float]
    distance_km: Mapped[float]
    elevation_gain_m: Mapped[int]
    trailhead_elevation_m: Mapped[int | None]
    high_point_elevation_m: Mapped[int | None]
    estimated_difficulty: Mapped[str] = mapped_column(
        String(8),
        Computed(
            "CASE WHEN distance_km + elevation_gain_m / 100.0 < 8 THEN 'easy' "
            "WHEN distance_km + elevation_gain_m / 100.0 < 16 THEN 'moderate' ELSE 'hard' END",
            persisted=True,
        ),
    )
    source_url: Mapped[str] = mapped_column(String(500))


def trailhead_point(
    longitude: float | SQLColumnExpression[float],
    latitude: float | SQLColumnExpression[float],
) -> Function[Any]:
    return func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), literal_column("4326"))


def geographic_point(
    longitude: float | SQLColumnExpression[float],
    latitude: float | SQLColumnExpression[float],
) -> Function[Any]:
    return func.geography(trailhead_point(longitude, latitude))


trails_table = Trail.__table__
trails_table.append_constraint(
    Index(
        "ix_trails_trailhead_geometry",
        trailhead_point(trails_table.c.longitude, trails_table.c.latitude),
        postgresql_using="gist",
    ).ddl_if(dialect="postgresql")
)
trails_table.append_constraint(
    Index(
        "ix_trails_trailhead_geography",
        geographic_point(trails_table.c.longitude, trails_table.c.latitude),
        postgresql_using="gist",
    ).ddl_if(dialect="postgresql")
)
