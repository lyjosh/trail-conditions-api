"""Trail catalog routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Float, func, select
from sqlalchemy.orm import Session

from trail_conditions.database import get_session
from trail_conditions.models import Trail, geographic_point
from trail_conditions.schemas import NearbyTrailRead, TrailRead

router = APIRouter(prefix="/trails", tags=["trails"])


@router.get("", response_model=list[TrailRead])
def list_trails(
    session: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Trail]:
    statement = select(Trail).order_by(Trail.slug).limit(limit).offset(offset)
    return list(session.scalars(statement))


@router.get("/nearby")
def nearby_trails(
    session: Annotated[Session, Depends(get_session)],
    latitude: Annotated[float, Query(ge=-90, le=90)],
    longitude: Annotated[float, Query(ge=-180, le=180)],
    radius_km: Annotated[float, Query(gt=0, le=200)] = 25,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[NearbyTrailRead]:
    origin = geographic_point(longitude, latitude)
    trailhead = geographic_point(Trail.longitude, Trail.latitude)
    distance = func.ST_Distance(trailhead, origin, type_=Float)
    statement = (
        select(Trail, distance)
        .where(func.ST_DWithin(trailhead, origin, radius_km * 1000))
        .order_by(distance, Trail.slug)
        .limit(limit)
    )
    return [
        NearbyTrailRead(
            **TrailRead.model_validate(trail).model_dump(), trailhead_distance_km=round(meters / 1000, 3)
        )
        for trail, meters in session.execute(statement)
    ]


@router.get("/{slug}", response_model=TrailRead, responses={404: {"description": "Trail not found"}})
def get_trail(slug: str, session: Annotated[Session, Depends(get_session)]) -> TrailRead:
    # Release the database connection before weather endpoints make network requests.
    with session.begin():
        trail = session.get(Trail, slug)
        if trail is None:
            raise HTTPException(status_code=404, detail="Trail not found")
        return TrailRead.model_validate(trail)
