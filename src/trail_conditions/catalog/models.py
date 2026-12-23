"""Spatial records associated with the canonical trail catalog."""

from datetime import datetime

from geoalchemy2 import Geometry, WKBElement
from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from trail_conditions.models import Base


class Provenance:
    source: Mapped[str] = mapped_column(String(60))
    source_id: Mapped[str] = mapped_column(String(200))
    source_url: Mapped[str] = mapped_column(String(500))
    license: Mapped[str] = mapped_column(String(120))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TrailRoute(Provenance, Base):
    __tablename__ = "trail_routes"
    __table_args__ = (
        UniqueConstraint("source", "source_id", name="uq_trail_routes_source"),
        CheckConstraint(
            "route_type IN ('loop', 'out_and_back', 'point_to_point')", name="ck_trail_routes_type",
        ),
        CheckConstraint("difficulty IN ('easy', 'moderate', 'hard')", name="ck_trail_routes_difficulty"),
        CheckConstraint("distance_m > 0", name="ck_trail_routes_length"),
        CheckConstraint(
            "ST_NPoints(geometry) BETWEEN 2 AND 20000 AND ST_IsValid(geometry) "
            "AND ST_CoveredBy(geometry, ST_MakeEnvelope(-180,-90,180,90,4326))",
            name="ck_trail_routes_geometry",
        ).ddl_if(dialect="postgresql"),
        Index("ix_trail_routes_geometry", "geometry", postgresql_using="gist").ddl_if(dialect="postgresql"),
    )

    trail_slug: Mapped[str] = mapped_column(ForeignKey("trails.slug", ondelete="CASCADE"), primary_key=True)
    geometry: Mapped[WKBElement] = mapped_column(
        Geometry("LINESTRING", srid=4326, spatial_index=False).with_variant(Text(), "sqlite")
    )
    route_type: Mapped[str] = mapped_column(String(16))
    difficulty: Mapped[str | None] = mapped_column(String(8))
    distance_m: Mapped[float]


class Peak(Provenance, Base):
    __tablename__ = "peaks"
    __table_args__ = (
        UniqueConstraint("source", "source_id", name="uq_peaks_source"),
        CheckConstraint("kind IN ('peak', 'viewpoint')", name="ck_peaks_kind"),
        CheckConstraint(
            "NOT ST_IsEmpty(geometry) AND ST_X(geometry) BETWEEN -180 AND 180 "
            "AND ST_Y(geometry) BETWEEN -90 AND 90", name="ck_peaks_geometry",
        ).ddl_if(dialect="postgresql"),
        Index("ix_peaks_geometry", "geometry", postgresql_using="gist").ddl_if(dialect="postgresql"),
    )

    slug: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(12))
    elevation_m: Mapped[float | None]
    geometry: Mapped[WKBElement] = mapped_column(
        Geometry("POINT", srid=4326, spatial_index=False).with_variant(Text(), "sqlite")
    )


class ElevationProfile(Provenance, Base):
    __tablename__ = "trail_elevation_profiles"
    __table_args__ = (
        CheckConstraint(
            "gain_m >= 0 AND loss_m >= 0 AND min_elevation_m <= max_elevation_m AND spacing_m > 0",
            name="ck_elevation_profile_stats",
        ),
    )

    trail_slug: Mapped[str] = mapped_column(
        ForeignKey("trail_routes.trail_slug", ondelete="CASCADE"), primary_key=True,
    )
    samples: Mapped[list[dict[str, float]]] = mapped_column(JSON)
    gain_m: Mapped[float]
    loss_m: Mapped[float]
    min_elevation_m: Mapped[float]
    max_elevation_m: Mapped[float]
    spacing_m: Mapped[float]
    method: Mapped[str] = mapped_column(String(80))
