"""Store distance and ascent difficulty estimates for every trail."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    op.add_column("trails", sa.Column(
        "estimated_difficulty", sa.String(8),
        sa.Computed(
            "CASE WHEN distance_km + elevation_gain_m / 100.0 < 8 THEN 'easy' "
            "WHEN distance_km + elevation_gain_m / 100.0 < 16 THEN 'moderate' ELSE 'hard' END",
            persisted=True,
        ), nullable=False,
    ))


def downgrade() -> None:
    op.drop_column("trails", "estimated_difficulty")
