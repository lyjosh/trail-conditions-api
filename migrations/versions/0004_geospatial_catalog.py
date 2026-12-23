"""Store sourced route geometry, peaks, and sampled elevation profiles."""

from alembic import op
from geoalchemy2 import Geometry
import sqlalchemy as sa

revision: str = "0004"
down_revision: str = "0003"


def provenance() -> tuple[sa.Column, ...]:
    return (
        sa.Column("source", sa.String(60), nullable=False),
        sa.Column("source_id", sa.String(200), nullable=False),
        sa.Column("source_url", sa.String(500), nullable=False),
        sa.Column("license", sa.String(120), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
    )


def upgrade() -> None:
    op.create_index(
        "ix_trails_trailhead_geometry", "trails",
        [sa.text("ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)")], postgresql_using="gist",
    )
    op.create_table(
        "trail_routes",
        sa.Column("trail_slug", sa.String(80), sa.ForeignKey("trails.slug", ondelete="CASCADE"), primary_key=True),
        sa.Column("geometry", Geometry("LINESTRING", srid=4326, spatial_index=False), nullable=False),
        sa.Column("route_type", sa.String(16), nullable=False),
        sa.Column("difficulty", sa.String(8)),
        sa.Column("distance_m", sa.Float(), nullable=False),
        *provenance(),
        sa.UniqueConstraint("source", "source_id", name="uq_trail_routes_source"),
        sa.CheckConstraint(
            "route_type IN ('loop', 'out_and_back', 'point_to_point')", name="ck_trail_routes_type",
        ),
        sa.CheckConstraint("difficulty IN ('easy', 'moderate', 'hard')", name="ck_trail_routes_difficulty"),
        sa.CheckConstraint("distance_m > 0", name="ck_trail_routes_length"),
        sa.CheckConstraint(
            "ST_NPoints(geometry) BETWEEN 2 AND 20000 AND ST_IsValid(geometry) "
            "AND ST_CoveredBy(geometry, ST_MakeEnvelope(-180,-90,180,90,4326))",
            name="ck_trail_routes_geometry",
        ),
    )
    op.create_index("ix_trail_routes_geometry", "trail_routes", ["geometry"], postgresql_using="gist")
    op.create_table(
        "peaks",
        sa.Column("slug", sa.String(80), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("elevation_m", sa.Float()),
        sa.Column("geometry", Geometry("POINT", srid=4326, spatial_index=False), nullable=False),
        *provenance(),
        sa.UniqueConstraint("source", "source_id", name="uq_peaks_source"),
        sa.CheckConstraint("kind IN ('peak', 'viewpoint')", name="ck_peaks_kind"),
        sa.CheckConstraint(
            "NOT ST_IsEmpty(geometry) AND ST_X(geometry) BETWEEN -180 AND 180 "
            "AND ST_Y(geometry) BETWEEN -90 AND 90", name="ck_peaks_geometry",
        ),
    )
    op.create_index("ix_peaks_geometry", "peaks", ["geometry"], postgresql_using="gist")
    op.create_table(
        "trail_elevation_profiles",
        sa.Column(
            "trail_slug", sa.String(80), sa.ForeignKey("trail_routes.trail_slug", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("samples", sa.JSON(), nullable=False),
        sa.Column("gain_m", sa.Float(), nullable=False),
        sa.Column("loss_m", sa.Float(), nullable=False),
        sa.Column("min_elevation_m", sa.Float(), nullable=False),
        sa.Column("max_elevation_m", sa.Float(), nullable=False),
        sa.Column("spacing_m", sa.Float(), nullable=False),
        sa.Column("method", sa.String(80), nullable=False),
        *provenance(),
        sa.CheckConstraint(
            "gain_m >= 0 AND loss_m >= 0 AND min_elevation_m <= max_elevation_m AND spacing_m > 0",
            name="ck_elevation_profile_stats",
        ),
    )


def downgrade() -> None:
    op.drop_table("trail_elevation_profiles")
    op.drop_table("peaks")
    op.drop_table("trail_routes")
    op.drop_index("ix_trails_trailhead_geometry", table_name="trails")
