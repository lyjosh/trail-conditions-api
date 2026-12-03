"""Trail weather and forecast REST endpoints."""

from datetime import UTC, datetime
from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request

from trail_conditions.errors import ForecastUnavailable
from trail_conditions.http_client import UpstreamError
from trail_conditions.schemas import TrailRead
from trail_conditions.trails import get_trail
from trail_conditions.weather import TrailForecast, TrailWeather, WeatherService

router = APIRouter(prefix="/trails", tags=["weather"])


def get_weather_service(request: Request) -> WeatherService:
    return cast(WeatherService, request.app.state.weather_service)


@router.get("/{slug}/weather", responses={404: {"description": "Trail not found"}})
async def get_weather(
    trail: Annotated[TrailRead, Depends(get_trail)],
    service: Annotated[WeatherService, Depends(get_weather_service)],
) -> TrailWeather:
    return await service.weather(trail, datetime.now(UTC))


@router.get(
    "/{slug}/forecast",
    responses={
        404: {"description": "Trail not found"},
        502: {"description": "NWS forecast unavailable"},
    },
)
async def get_forecast(
    trail: Annotated[TrailRead, Depends(get_trail)],
    service: Annotated[WeatherService, Depends(get_weather_service)],
) -> TrailForecast:
    try:
        return await service.forecast(trail)
    except UpstreamError as error:
        raise ForecastUnavailable("NWS forecast unavailable") from error
