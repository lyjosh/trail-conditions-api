"""Shared provider snapshot for a private trip."""

from asyncio import gather, timeout
from collections.abc import Awaitable
from datetime import UTC, date, datetime, time
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from redis.exceptions import RedisError

from trail_conditions.access import AccessService, TrailheadAccess
from trail_conditions.accounts.dependencies import AccountDB, CurrentUser
from trail_conditions.conditions import TrailConditions, estimate_conditions
from trail_conditions.http_client import UpstreamError
from trail_conditions.nws import Station, WeatherObservation
from trail_conditions.planning import HikingWindow
from trail_conditions.planning_routes import get_access_service
from trail_conditions.recommendations import Recommendation, WindowStatus, build_recommendation
from trail_conditions.rate_limit import RateLimiter
from trail_conditions.request_logging import LOGGER
from trail_conditions.schemas import TrailRead
from trail_conditions.snowpack import SnowpackReading
from trail_conditions.trips.planning import TripPlan, build_trip_plan
from trail_conditions.trips.routes import PrivateTripRoute, owned_trip
from trail_conditions.weather import PACIFIC, Component, TrailForecast, WeatherService
from trail_conditions.weather_routes import get_weather_service

PROVIDER_DEADLINE_SECONDS = 18

router = APIRouter(prefix="/trips", tags=["trip conditions"], route_class=PrivateTripRoute)


class CurrentWeather(BaseModel):
    as_of: datetime
    station: Station | None
    observation: WeatherObservation | None
    snowpack: SnowpackReading | None
    unavailable_components: list[Component]


class SameDayAdvice(BaseModel):
    local_date: date
    window_status: WindowStatus
    start_window: HikingWindow | None
    equipment: list[Recommendation]
    clothing: list[Recommendation]


class TripConditions(BaseModel):
    checked_at: datetime
    current: CurrentWeather | None
    estimate: TrailConditions | None
    forecast: TrailForecast | None
    access: TrailheadAccess | None
    same_day_advice: SameDayAdvice | None
    plan: TripPlan


async def provider_result[T](task: Awaitable[T]) -> T | None:
    try:
        async with timeout(PROVIDER_DEADLINE_SECONDS):
            return await task
    except (UpstreamError, TimeoutError):
        return None


async def collect_conditions(
    trail: TrailRead, day: date | None, pace: float, now: datetime,
    weather: WeatherService, access: AccessService, *, start: time | None = None,
) -> TripConditions:
    snapshot, forecast, road = await gather(
        provider_result(weather.weather(trail, now)),
        provider_result(weather.forecast(trail)),
        provider_result(access.report(trail.slug, now)),
    )
    current = estimate = advice = None
    if snapshot is not None:
        current = CurrentWeather(
            as_of=snapshot.as_of, station=snapshot.station, observation=snapshot.current_station_observation,
            snowpack=snapshot.nearby_snowpack, unavailable_components=snapshot.unavailable_components,
        )
        estimate = estimate_conditions(snapshot, high_point_elevation_m=trail.high_point_elevation_m)
        today = now.astimezone(PACIFIC).date()
        if day == today == snapshot.as_of.astimezone(PACIFIC).date() and road is not None:
            recommendation = build_recommendation(trail, estimate, road, now, pace)
            advice = SameDayAdvice(
                local_date=today, window_status=recommendation.window_status,
                start_window=(recommendation.start_window if road.status == "reported_open"
                              and road.source_status == "available"
                              and estimate.overall in {"lower_concern", "elevated_concern"}
                              and estimate.data_freshness.current_observation.status == "fresh" else None),
                equipment=recommendation.equipment,
                clothing=recommendation.clothing,
            )
    plan, scoped_forecast = build_trip_plan(trail, day, start, pace, now, forecast, estimate, road)
    return TripConditions(
        checked_at=now, current=current, estimate=estimate, forecast=scoped_forecast,
        access=road, same_day_advice=advice, plan=plan,
    )


async def enforce_trip_rate_limit(request: Request, owner: UUID) -> None:
    limiter: RateLimiter | None = getattr(request.app.state, "trip_conditions_limiter", None)
    if limiter is None:
        return
    try:
        retry_after = await limiter.retry_after(str(owner))
    except RedisError:
        if request.app.state.settings.environment == "production":
            raise HTTPException(503, "Trip conditions temporarily unavailable") from None
        return
    if retry_after is not None:
        raise HTTPException(429, "Rate limit exceeded", headers={"Retry-After": str(retry_after)})


@router.get("/{trip_id}/conditions")
async def get_trip_conditions(
    trip_id: UUID, request: Request, db: AccountDB, user: CurrentUser,
    weather: Annotated[WeatherService, Depends(get_weather_service)],
    access: Annotated[AccessService, Depends(get_access_service)],
) -> TripConditions:
    owner = user.id
    trip, trail = owned_trip(db, owner, trip_id)
    day, start, pace = trip.planned_on, trip.start_time, trip.pace_kmh
    trail_data = TrailRead.model_validate(trail)
    db.rollback()
    await enforce_trip_rate_limit(request, owner)
    result = await collect_conditions(trail_data, day, pace, datetime.now(UTC), weather, access, start=start)
    weather_status = ("unavailable" if result.current is None else
                      "partial" if result.current.unavailable_components else "available")
    access_status = result.access.source_status if result.access else "unavailable"
    forecast_status = result.plan.forecast_status
    if weather_status != "available" or access_status in {"partial", "unavailable"} or forecast_status != "available":
        LOGGER.info("trip_conditions.degraded", extra={"context": {
            "request_id": getattr(request.state, "request_id", None),
            "weather_status": weather_status,
            "access_status": access_status,
            "forecast_status": forecast_status,
        }})
    return result
