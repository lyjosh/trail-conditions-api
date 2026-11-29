"""Create the trail catalog."""

from alembic import op
import sqlalchemy as sa

revision: str = "0001"
down_revision: str | None = None


def upgrade() -> None:
    op.create_table(
        "trails",
        sa.Column("slug", sa.String(80), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("region", sa.String(120), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("distance_km", sa.Float(), nullable=False),
        sa.Column("elevation_gain_m", sa.Integer(), nullable=False),
        sa.Column("trailhead_elevation_m", sa.Integer(), nullable=True),
        sa.Column("high_point_elevation_m", sa.Integer(), nullable=True),
        sa.Column("source_url", sa.String(500), nullable=False),
        sa.CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_trails_latitude"),
        sa.CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_trails_longitude"),
        sa.CheckConstraint("distance_km > 0", name="ck_trails_positive_distance"),
        sa.CheckConstraint("elevation_gain_m >= 0", name="ck_trails_elevation_gain"),
    )


def downgrade() -> None:
    op.drop_table("trails")
