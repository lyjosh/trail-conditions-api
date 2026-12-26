"""Persistent plans and their equipment."""

from datetime import date, datetime, time
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, false, func
from sqlalchemy.orm import Mapped, mapped_column

from trail_conditions.models import Base

Category = Literal[
    "essentials", "clothing", "footwear", "food_water", "navigation",
    "emergency", "weather", "personal",
]
CATEGORY_CHECK = "category IN ('essentials','clothing','footwear','food_water','navigation','emergency','weather','personal')"


class Trip(Base):
    __tablename__ = "trips"
    __table_args__ = (
        CheckConstraint("pace_kmh BETWEEN 1 AND 8", name="ck_trips_pace"),
        CheckConstraint("start_time IS NULL OR planned_on IS NOT NULL", name="ck_trips_start_date"),
        CheckConstraint("length(notes) <= 5000", name="ck_trips_notes"),
        Index("ix_trips_owner_planned", "owner_id", "planned_on"),
        Index("ix_trips_trail_slug", "trail_slug"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    trail_slug: Mapped[str] = mapped_column(ForeignKey("trails.slug", ondelete="RESTRICT"))
    planned_on: Mapped[date | None]
    start_time: Mapped[time | None]
    pace_kmh: Mapped[float] = mapped_column(server_default="4")
    notes: Mapped[str] = mapped_column(Text, server_default="")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChecklistItem(Base):
    __tablename__ = "trip_checklist_items"
    __table_args__ = (
        CheckConstraint(CATEGORY_CHECK, name="ck_checklist_category"),
        CheckConstraint("quantity BETWEEN 1 AND 999", name="ck_checklist_quantity"),
        CheckConstraint("length(trim(label)) BETWEEN 1 AND 120", name="ck_checklist_label"),
        Index("ix_checklist_trip_id", "trip_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    trip_id: Mapped[UUID] = mapped_column(ForeignKey("trips.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(12))
    quantity: Mapped[int] = mapped_column(server_default="1")
    packed: Mapped[bool] = mapped_column(server_default=false())
