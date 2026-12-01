"""Trip recommendations and vehicular trailhead access endpoints."""

from asyncio import gather
from datetime import UTC, datetime
from typing import Annotated, cast

from fastapi import APIRouter, Depends, Query, Request

from trail_conditions.access import AccessService, TrailheadAccess
from trail_conditions.conditions import estimate_conditions
from trail_conditions.planning import DEFAULT_PACE_KMH
from trail_conditions.recommendations import TrailRecommendation, build_recommendation
from trail_conditions.schemas import TrailRead
from trail_conditions.trails import get_trail
from trail_conditions.weather import WeatherService
from trail_conditions.weather_routes import get_weather_service

router = APIRouter(prefix="/trails", tags=["planning"])


def get_access_service(request: Request) -> AccessService:
    return cast(AccessService, request.app.state.access_service)


@router.get("/{slug}/accessibility", responses={404: {"description": "Trail not found"}})
async def get_accessibility(
    trail: Annotated[TrailRead, Depends(get_trail)],
    access: Annotated[AccessService, Depends(get_access_service)],
) -> TrailheadAccess:
    return await access.report(trail.slug, datetime.now(UTC))


@router.get("/{slug}/recommendations", responses={404: {"description": "Trail not found"}})
async def get_recommendations(
    trail: Annotated[TrailRead, Depends(get_trail)],
    access: Annotated[AccessService, Depends(get_access_service)],
    weather: Annotated[WeatherService, Depends(get_weather_service)],
    pace_kmh: Annotated[float, Query(ge=1, le=8)] = DEFAULT_PACE_KMH,
) -> TrailRecommendation:
    as_of = datetime.now(UTC).replace(microsecond=0)
    snapshot, access_report = await gather(weather.weather(trail, as_of), access.report(trail.slug, as_of))
    conditions = estimate_conditions(snapshot, high_point_elevation_m=trail.high_point_elevation_m)
    return build_recommendation(trail, conditions, access_report, as_of, pace_kmh)
