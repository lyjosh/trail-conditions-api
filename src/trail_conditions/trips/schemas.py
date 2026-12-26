"""Request and response contracts for private plans."""

from datetime import date, datetime, time
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from trail_conditions.planning import DEFAULT_PACE_KMH
from trail_conditions.schemas import TrailRead

PlanDate = Annotated[date, Field(ge=date(1900, 1, 1), le=date(2100, 12, 31))]
Pace = Annotated[float, Field(ge=1, le=8, allow_inf_nan=False)]
TripStatus = Literal["upcoming", "undated", "past", "completed"]


class TripUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    planned_on: PlanDate | None = None
    start_time: time | None = None
    pace_kmh: Pace = DEFAULT_PACE_KMH
    notes: str = Field(default="", max_length=5000)
    completed: bool = False


class TripCreate(TripUpdate):
    trail_slug: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9-]+$")


class TripSummary(BaseModel):
    id: UUID
    trail: TrailRead
    planned_on: date | None
    start_time: time | None
    pace_kmh: float
    completed_at: datetime | None
    status: TripStatus


class TripRead(TripSummary):
    notes: str
