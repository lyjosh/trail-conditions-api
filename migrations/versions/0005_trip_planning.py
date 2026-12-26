"""Add private trips and packing checklist items."""

from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    op.create_table(
        "trips",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("trail_slug", sa.String(80), sa.ForeignKey("trails.slug", ondelete="RESTRICT"), nullable=False),
        sa.Column("planned_on", sa.Date()),
        sa.Column("start_time", sa.Time()),
        sa.Column("pace_kmh", sa.Float(), server_default="4", nullable=False),
        sa.Column("notes", sa.Text(), server_default="", nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("pace_kmh BETWEEN 1 AND 8", name="ck_trips_pace"),
        sa.CheckConstraint("start_time IS NULL OR planned_on IS NOT NULL", name="ck_trips_start_date"),
        sa.CheckConstraint("length(notes) <= 5000", name="ck_trips_notes"),
    )
    op.create_index("ix_trips_owner_planned", "trips", ["owner_id", "planned_on"])
    op.create_index("ix_trips_trail_slug", "trips", ["trail_slug"])
    op.create_table(
        "trip_checklist_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("trip_id", sa.Uuid(), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("category", sa.String(12), nullable=False),
        sa.Column("quantity", sa.Integer(), server_default="1", nullable=False),
        sa.Column("packed", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.CheckConstraint(
            "category IN ('essentials','clothing','footwear','food_water','navigation','emergency','weather','personal')",
            name="ck_checklist_category",
        ),
        sa.CheckConstraint("quantity BETWEEN 1 AND 999", name="ck_checklist_quantity"),
        sa.CheckConstraint("length(trim(label)) BETWEEN 1 AND 120", name="ck_checklist_label"),
    )
    op.create_index("ix_checklist_trip_id", "trip_checklist_items", ["trip_id"])


def downgrade() -> None:
    op.drop_table("trip_checklist_items")
    op.drop_table("trips")
