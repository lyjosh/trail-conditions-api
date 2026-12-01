from datetime import UTC, datetime, timedelta

import pytest

from trail_conditions.condition_quality import Freshness, station_freshness
from trail_conditions.condition_rules import RiskLevel
from trail_conditions.conditions import ConditionClass, classify_conditions, estimate_conditions
from trail_conditions.nws import Station, WeatherObservation
from trail_conditions.precipitation import summarize_precipitation
from trail_conditions.snowpack import SnowpackReading
from trail_conditions.weather import TrailheadElevation, TrailWeather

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
    estimate = estimate_conditions(empty_weather, high_point_elevation_m=1500)

    assert estimate.trail_slug == "example"
    assert estimate.estimated_at == AS_OF
    assert estimate.data_kind == "estimate"
    assert estimate.observation_station is None
    assert estimate.unavailable_weather_components == ["nws_station"]
    assert estimate.high_point.elevation_m == 1500
    assert estimate.high_point.air_temperature.band == "unknown"
    assert estimate.high_point_minus_trailhead_c is None
    assert estimate.overall == "insufficient_data"
    assert estimate.confidence.level == "unknown"


def test_estimate_compares_trailhead_and_high_point(empty_weather: TrailWeather) -> None:
    reading = WeatherObservation(
        observed_at=AS_OF,
        temperature_c=5,
        wind_speed_kmh=35,
        description=None,
        precipitation_last_hour_mm=2,
    )
    weather = empty_weather.model_copy(update={
        "station": Station(identifier="TEST", name="Test Station", elevation_m=500),
        "current_station_observation": reading,
        "trailhead_elevation": TrailheadElevation(meters=500, source="trail_catalog"),
        "station_precipitation_24h": summarize_precipitation([reading], AS_OF - timedelta(days=1), AS_OF),
    })

    estimate = estimate_conditions(weather, high_point_elevation_m=1500)

    assert estimate.trailhead.air_temperature.celsius == 5
    assert estimate.high_point.air_temperature.celsius == -1.5
    assert estimate.high_point_minus_trailhead_c == -6.5
    assert estimate.trailhead.mud.level == "moderate"
    assert estimate.high_point.ice.level == "moderate"
    assert estimate.nearby_wind_exposure.risk.level == "moderate"
    assert estimate.overall == "elevated_concern"
    assert estimate.confidence.level == "low"
    assert estimate.confidence.precipitation_measured_hours == 1


@pytest.mark.parametrize(
    "risks,overall",
    [
        (["high", "unknown", "moderate"], "high_concern"),
        (["moderate", "unknown"], "elevated_concern"),
        (["low", "unknown"], "insufficient_data"),
        (["low", "low"], "lower_concern"),
        ([], "insufficient_data"),
    ],
)
def test_classification_preserves_detected_hazards_and_missing_evidence(
    risks: list[RiskLevel], overall: ConditionClass
) -> None:
    assert classify_conditions(risks) == overall


def test_stale_current_and_snow_are_reported_but_excluded(empty_weather: TrailWeather) -> None:
    yesterday = AS_OF - timedelta(days=1)
    reading = WeatherObservation(
        observed_at=yesterday,
        temperature_c=-8,
        wind_speed_kmh=70,
        description=None,
        precipitation_last_hour_mm=None,
    )
    snowpack = SnowpackReading(
        station_triplet="679:WA:SNTL",
        station_name="Paradise",
        observed_on=(AS_OF - timedelta(days=3)).date(),
        snow_depth_mm=500,
        snow_water_equivalent_mm=100,
    )
    weather = empty_weather.model_copy(update={
        "station": Station(identifier="TEST", name=None, elevation_m=500),
        "current_station_observation": reading,
        "nearby_snowpack": snowpack,
    })

    estimate = estimate_conditions(weather, high_point_elevation_m=1500)

    assert estimate.data_freshness.current_observation.status == "stale"
    assert estimate.data_freshness.current_observation.observed_at == yesterday
    assert estimate.data_freshness.nearby_snowpack.status == "stale"
    assert estimate.data_freshness.nearby_snowpack.station_triplet == "679:WA:SNTL"
    assert estimate.high_point.air_temperature.celsius is None
    assert estimate.high_point.snow.level == "unknown"
    assert estimate.nearby_wind_exposure.risk.level == "unknown"
    assert estimate.confidence.level == "unknown"


@pytest.mark.parametrize(
    "age,status",
    [
        (None, "missing"),
        (timedelta(seconds=-1), "future"),
        (timedelta(hours=3), "fresh"),
        (timedelta(hours=3, seconds=1), "stale"),
    ],
)
def test_station_freshness_boundary(age: timedelta | None, status: Freshness) -> None:
    timestamp = AS_OF - age if age is not None else None
    assert station_freshness(timestamp, AS_OF).status == status


def test_complete_warm_dry_evidence_supports_moderate_confidence(empty_weather: TrailWeather) -> None:
    readings = [
        WeatherObservation(
            observed_at=AS_OF - timedelta(hours=hour),
            temperature_c=15,
            wind_speed_kmh=10,
            wind_gust_kmh=15,
            description=None,
            precipitation_last_hour_mm=0,
        )
        for hour in range(24)
    ]
    weather = empty_weather.model_copy(update={
        "station": Station(identifier="TEST", name=None, elevation_m=500),
        "current_station_observation": readings[0],
        "station_history": readings,
        "station_precipitation_24h": summarize_precipitation(readings, AS_OF - timedelta(days=1), AS_OF),
        "trailhead_elevation": TrailheadElevation(meters=500, source="usgs_epqs"),
        "nearby_snowpack": SnowpackReading(
            station_triplet="679:WA:SNTL",
            station_name="Paradise",
            observed_on=AS_OF.date(),
            snow_depth_mm=0,
            snow_water_equivalent_mm=0,
        ),
        "unavailable_components": [],
    })

    estimate = estimate_conditions(weather, high_point_elevation_m=1500)

    assert estimate.overall == "lower_concern"
    assert estimate.confidence.level == "moderate"
    assert estimate.confidence.assessed_hazards == estimate.confidence.total_hazards == 7
    assert estimate.confidence.precipitation_measured_hours == 24
