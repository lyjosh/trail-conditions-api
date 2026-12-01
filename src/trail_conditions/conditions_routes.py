"""Trail conditions REST endpoint."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from trail_conditions.conditions import TrailConditions, estimate_conditions
from trail_conditions.schemas import TrailRead
from trail_conditions.trails import get_trail
from trail_conditions.weather import WeatherService
from trail_conditions.weather_routes import get_weather_service

router = APIRouter(prefix="/trails", tags=["conditions"])


@router.get("/{slug}/conditions", responses={404: {"description": "Trail not found"}})
async def get_conditions(
    trail: Annotated[TrailRead, Depends(get_trail)],
    service: Annotated[WeatherService, Depends(get_weather_service)],
) -> TrailConditions:
    weather = await service.weather(trail, datetime.now(UTC))
    return estimate_conditions(weather, high_point_elevation_m=trail.high_point_elevation_m)
