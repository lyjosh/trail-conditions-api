"""Persistent trail catalog models."""

from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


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
    source_url: Mapped[str] = mapped_column(String(500))
