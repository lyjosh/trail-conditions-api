from datetime import UTC, datetime, timedelta

import pytest

from trail_conditions.conditions import estimate_conditions
from trail_conditions.precipitation import summarize_precipitation
from trail_conditions.weather import TrailWeather

AS_OF = datetime(2026, 11, 30, 20, tzinfo=UTC)


@pytest.fixture
def empty_weather() -> TrailWeather:
    return TrailWeather(
        trail_slug="example",
        as_of=AS_OF,
        station=None,
        current_station_observation=None,
        station_history=[],
        station_precipitation_24h=summarize_precipitation([], AS_OF - timedelta(days=1), AS_OF),
        trailhead_elevation=None,
        temperature_estimates=None,
        nearby_snowpack=None,
        unavailable_components=["nws_station"],
    )


def test_estimate_preserves_weather_provenance_without_network(empty_weather: TrailWeather) -> None:
    estimate = estimate_conditions(empty_weather)

    assert estimate.trail_slug == "example"
    assert estimate.estimated_at == AS_OF
    assert estimate.data_kind == "estimate"
    assert estimate.observation_station is None
    assert estimate.unavailable_weather_components == ["nws_station"]
