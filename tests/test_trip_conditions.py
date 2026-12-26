from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

import pytest

from trail_conditions.access import TrailheadAccess
from trail_conditions.http_client import UpstreamError
from trail_conditions.precipitation import summarize_precipitation
from trail_conditions.seed import load_trails
from trail_conditions.trips.conditions import collect_conditions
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
