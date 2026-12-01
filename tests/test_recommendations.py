from datetime import UTC, datetime, timedelta

import pytest

from trail_conditions.conditions import TrailConditions, estimate_conditions
from trail_conditions.nws import Station, WeatherObservation
from trail_conditions.precipitation import summarize_precipitation
from trail_conditions.recommendations import clothing_recommendations, equipment_recommendations
from trail_conditions.weather import TrailheadElevation, TrailWeather

AS_OF = datetime(2026, 12, 1, 18, tzinfo=UTC)


def conditions_at(temperature: float | None) -> TrailConditions:
    observation = WeatherObservation(
        observed_at=AS_OF,
        temperature_c=temperature,
        wind_speed_kmh=None,
        description=None,
        precipitation_last_hour_mm=3,
    )
    weather = TrailWeather(
        trail_slug="example",
        as_of=AS_OF,
        station=Station(identifier="TEST", name=None, elevation_m=500),
        current_station_observation=observation,
        station_history=[observation],
        station_precipitation_24h=summarize_precipitation(
            [observation], AS_OF - timedelta(days=1), AS_OF
        ),
        trailhead_elevation=TrailheadElevation(meters=500, source="trail_catalog"),
        temperature_estimates=None,
        nearby_snowpack=None,
        unavailable_components=[],
    )
    return estimate_conditions(weather, high_point_elevation_m=1500)


@pytest.mark.parametrize("temperature,extra", [
    (10, "Insulating layer, warm hat, and gloves"),
    (None, "Spare insulating layer"),
    (20, None),
])
def test_clothing_suggestions_use_route_temperature_and_unknowns(
    temperature: float | None, extra: str | None
) -> None:
    items = [item.item for item in clothing_recommendations(conditions_at(temperature))]
    assert items[:2] == ["Moisture-wicking layers", "Waterproof windproof shell"]
    assert items[2:] == ([extra] if extra else [])


def test_equipment_suggestions_add_traction_and_tread_for_elevated_surface_risks() -> None:
    items = {item.item for item in equipment_recommendations(conditions_at(5))}
    assert "Headlamp and spare batteries" in items
    assert "Traction suited to the terrain" in items
    assert "Footwear with good tread" in items


def test_equipment_suggestions_preserve_basics_when_surfaces_are_unknown() -> None:
    items = {item.item for item in equipment_recommendations(conditions_at(None))}
    assert "Offline map and backup navigation" in items
    assert "Traction suited to the terrain" not in items
    assert "Footwear with good tread" not in items
