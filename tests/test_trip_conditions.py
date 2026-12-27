from asyncio import Event
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI, HTTPException, Request
from redis.exceptions import RedisError

from trail_conditions.access import TrailheadAccess
from trail_conditions.config import Settings
from trail_conditions.http_client import UpstreamError
from trail_conditions.precipitation import summarize_precipitation
from trail_conditions.seed import load_trails
from trail_conditions.trips import conditions
from trail_conditions.trips.conditions import collect_conditions, enforce_trip_rate_limit
from trail_conditions.weather import TrailWeather


@pytest.mark.anyio
async def test_collect_conditions_reuses_snapshot_and_keeps_partial_results() -> None:
    trail = load_trails()[0]
    now = datetime(2026, 12, 26, 18, tzinfo=UTC)
    snapshot = TrailWeather(
        trail_slug=trail.slug, as_of=now, station=None, current_station_observation=None, station_history=[],
        station_precipitation_24h=summarize_precipitation([], now - timedelta(days=1), now),
        trailhead_elevation=None, temperature_estimates=None, nearby_snowpack=None,
        unavailable_components=["nws_station"],
    )
    road = TrailheadAccess(trail_slug=trail.slug, checked_at=now, status="unknown",
                           source_status="unavailable", source_url=None, roads=[])
    weather = Mock(weather=AsyncMock(return_value=snapshot), forecast=AsyncMock(side_effect=UpstreamError("offline")))
    access = Mock(report=AsyncMock(return_value=road))
    result = await collect_conditions(trail, now.date(), 3.5, now, weather, access)

    assert result.forecast is None
    assert result.current is not None and result.current.unavailable_components == ["nws_station"]
    assert result.estimate is not None and result.estimate.overall == "insufficient_data"
    assert result.access == road
    assert result.same_day_advice is not None
    weather.weather.assert_awaited_once_with(trail, now)
    weather.forecast.assert_awaited_once_with(trail)
    access.report.assert_awaited_once_with(trail.slug, now)


@pytest.mark.anyio
async def test_future_does_not_reuse_same_day_advice_and_marks_official_closure() -> None:
    from datetime import time

    trail = load_trails()[0]
    now = datetime(2026, 12, 26, 18, tzinfo=UTC)
    road = TrailheadAccess(trail_slug=trail.slug, checked_at=now, status="reported_closed",
                           source_status="available", source_url="https://example.com", roads=[])
    weather = Mock(weather=AsyncMock(side_effect=UpstreamError("offline")),
                   forecast=AsyncMock(side_effect=UpstreamError("offline")))
    result = await collect_conditions(trail, now.date() + timedelta(days=2), 4, now, weather,
                                      Mock(report=AsyncMock(return_value=road)), start=time(23))
    assert result.same_day_advice is None
    assert result.plan.scope == "future"
    assert result.plan.daylight and result.plan.daylight.local_date == now.date() + timedelta(days=2)
    warnings = {warning.code: warning for warning in result.plan.warnings}
    assert warnings["road_closed"].kind == "official_access"
    assert warnings["road_closed"].severity == "critical"
    assert warnings["start_outside_window"].kind == "daylight"
    assert warnings["conditions_incomplete"].kind == "data_availability"


def test_forecast_scope_and_staleness() -> None:
    from trail_conditions.nws import ForecastPeriod
    from trail_conditions.trips.planning import scope_forecast
    from trail_conditions.weather import TrailForecast

    now = datetime(2026, 12, 26, 18, tzinfo=UTC)
    def period(start: datetime) -> ForecastPeriod:
        return ForecastPeriod(starts_at=start, ends_at=start + timedelta(hours=1), temperature_c=5,
                              precipitation_probability_pct=None, wind_speed_min_kmh=None,
                              wind_speed_max_kmh=None, wind_direction=None, description=None)

    today, tomorrow = period(now), period(now + timedelta(days=1))
    forecast = TrailForecast(trail_slug="hurricane-hill", updated_at=now - timedelta(hours=13),
                             periods=[today, tomorrow])
    selected, status = scope_forecast(forecast, now.date() + timedelta(days=1), now)
    assert selected and selected.periods == [tomorrow] and status == "stale"
    assert scope_forecast(forecast, now.date() + timedelta(days=8), now) == (None, "out_of_range")


@pytest.mark.anyio
async def test_provider_deadline_keeps_completed_reports(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conditions, "PROVIDER_DEADLINE_SECONDS", 0.02)
    trail = load_trails()[0]
    now = datetime(2026, 12, 26, 18, tzinfo=UTC)
    cancelled = Event()

    async def hanging_provider(*_args: object) -> None:
        try:
            await Event().wait()
        finally:
            cancelled.set()

    road = TrailheadAccess(trail_slug=trail.slug, checked_at=now, status="reported_closed",
                           source_status="available", source_url="https://example.com", roads=[])
    weather = Mock(weather=AsyncMock(side_effect=hanging_provider),
                   forecast=AsyncMock(side_effect=UpstreamError("offline")))
    result = await collect_conditions(trail, now.date(), 4, now, weather,
                                      Mock(report=AsyncMock(return_value=road)))

    assert cancelled.is_set()
    assert result.current is None and result.forecast is None
    assert result.access == road and result.plan.daylight is not None


@pytest.mark.anyio
@pytest.mark.parametrize("production", [False, True])
async def test_trip_condition_throttle_when_redis_is_unavailable(production: bool) -> None:
    app = FastAPI()
    app.state.settings = Settings(
        environment="production" if production else "development",
        redis_url="redis://localhost",
        auth_allowed_origins=["https://trailmark.example"],
        _env_file=None,
    )
    app.state.trip_conditions_limiter = Mock(retry_after=AsyncMock(side_effect=RedisError("offline")))
    request = Request({"type": "http", "app": app})
    owner_id = uuid4()

    if production:
        with pytest.raises(HTTPException) as failure:
            await enforce_trip_rate_limit(request, owner_id)
        assert failure.value.status_code == 503
    else:
        await enforce_trip_rate_limit(request, owner_id)
    app.state.trip_conditions_limiter.retry_after.assert_awaited_once_with(str(owner_id))
