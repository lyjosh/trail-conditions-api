"""Enable PostGIS and index trailhead coordinates for radius queries."""

from alembic import op
from sqlalchemy import text

revision: str = "0002"
down_revision: str = "0001"


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.create_index(
        "ix_trails_trailhead_geography",
        "trails",
        [text("geography(ST_SetSRID(ST_MakePoint(longitude, latitude), 4326))")],
        postgresql_using="gist",
    )


def downgrade() -> None:
    op.drop_index("ix_trails_trailhead_geography", table_name="trails")
