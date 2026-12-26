"""Authenticated trip routes with ownership and Pacific scheduling checks."""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse

from trail_conditions.accounts.dependencies import AccountDB, CurrentUser
from trail_conditions.models import Trail
from trail_conditions.schemas import TrailRead
from trail_conditions.trips.models import Trip
from trail_conditions.trips.schemas import TripCreate, TripRead, TripStatus, TripSummary, TripUpdate
from trail_conditions.weather import PACIFIC


class PrivateTripRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def private(request: Request) -> Response:
            try:
                response = await handler(request)
            except RequestValidationError:
                response = JSONResponse({"detail": "Invalid trip or checklist data"}, status_code=422)
            except HTTPException as error:
                response = JSONResponse({"detail": error.detail}, status_code=error.status_code, headers=error.headers)
            response.headers["Cache-Control"] = "no-store"
            return response

        return private


router = APIRouter(prefix="/trips", tags=["trips"], route_class=PrivateTripRoute)


def owned_trip(db: Session, owner_id: UUID, trip_id: UUID, *, lock: bool = False) -> tuple[Trip, Trail]:
    statement = select(Trip, Trail).join(Trail).where(Trip.id == trip_id, Trip.owner_id == owner_id)
    if lock:
        statement = statement.with_for_update(of=Trip)
    row = db.execute(statement).one_or_none()
    if row is None:
        raise HTTPException(404, "Trip not found")
    return row[0], row[1]


def apply_update(trip: Trip, payload: TripUpdate) -> None:
    fields = payload.model_dump(exclude_unset=True, exclude={"completed", "trail_slug"})
    if "planned_on" in fields and fields["planned_on"] is None and "start_time" not in fields:
        fields["start_time"] = None
    day = fields.get("planned_on", trip.planned_on)
    clock = fields.get("start_time", trip.start_time)
    if clock is not None:
        if day is None or clock.tzinfo is not None:
            raise HTTPException(422, "Use a planned date and a Pacific time without an offset")
        local = datetime.combine(day, clock, tzinfo=PACIFIC)
        if local.utcoffset() != local.replace(fold=1).utcoffset():
            raise HTTPException(422, "Choose a start time outside the daylight saving time transition")
    for key, value in fields.items():
        setattr(trip, key, value)
    if "completed" in payload.model_fields_set:
        if payload.completed and trip.completed_at is None:
            trip.completed_at = datetime.now(UTC)
        elif not payload.completed:
            trip.completed_at = None


def summary(trip: Trip, trail: Trail) -> TripSummary:
    today = datetime.now(PACIFIC).date()
    if trip.completed_at is not None:
        status = "completed"
    elif trip.planned_on is None:
        status = "undated"
    else:
        status = "upcoming" if trip.planned_on >= today else "past"
    return TripSummary(
        id=trip.id, trail=TrailRead.model_validate(trail), planned_on=trip.planned_on,
        start_time=trip.start_time, pace_kmh=trip.pace_kmh, completed_at=trip.completed_at,
        status=status,
    )


def trip_read(trip: Trip, trail: Trail) -> TripRead:
    return TripRead(**summary(trip, trail).model_dump(), notes=trip.notes)


@router.get("")
def list_trips(
    db: AccountDB, user: CurrentUser, status: TripStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[TripSummary]:
    today = datetime.now(PACIFIC).date()
    statement = select(Trip, Trail).join(Trail).where(Trip.owner_id == user.id)
    if status == "completed":
        statement = statement.where(Trip.completed_at.is_not(None))
    elif status is not None:
        date_filter = {
            "upcoming": Trip.planned_on >= today, "past": Trip.planned_on < today,
            "undated": Trip.planned_on.is_(None),
        }[status]
        statement = statement.where(Trip.completed_at.is_(None), date_filter)
    return [
        summary(trip, trail) for trip, trail in db.execute(
            statement.order_by(Trip.planned_on.asc().nulls_last(), Trip.created_at.desc(), Trip.id)
            .limit(limit).offset(offset)
        )
    ]


@router.post("", status_code=201)
def create_trip(payload: TripCreate, db: AccountDB, user: CurrentUser) -> TripRead:
    trail = db.get(Trail, payload.trail_slug)
    if trail is None:
        raise HTTPException(404, "Trail not found")
    trip = Trip(owner_id=user.id, trail_slug=trail.slug)
    apply_update(trip, payload)
    db.add(trip)
    db.flush()
    result = trip_read(trip, trail)
    db.commit()
    return result


@router.get("/{trip_id}")
def get_trip(trip_id: UUID, db: AccountDB, user: CurrentUser) -> TripRead:
    return trip_read(*owned_trip(db, user.id, trip_id))


@router.patch("/{trip_id}")
def update_trip(trip_id: UUID, payload: TripUpdate, db: AccountDB, user: CurrentUser) -> TripRead:
    trip, trail = owned_trip(db, user.id, trip_id, lock=True)
    apply_update(trip, payload)
    result = trip_read(trip, trail)
    db.commit()
    return result


@router.delete("/{trip_id}", status_code=204)
def delete_trip(trip_id: UUID, db: AccountDB, user: CurrentUser) -> Response:
    trip, _ = owned_trip(db, user.id, trip_id, lock=True)
    db.delete(trip)
    db.commit()
    return Response(status_code=204)
