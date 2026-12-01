from datetime import UTC, datetime, timedelta

import pytest

from trail_conditions.condition_rules import (
    FreezeThawSignal,
    TemperatureBand,
    analyze_temperature,
    assess_ice,
    assess_mud,
    assess_snow,
    assess_wind,
    detect_freeze_thaw,
)
from trail_conditions.nws import WeatherObservation
from trail_conditions.precipitation import PrecipitationSummary
from trail_conditions.snowpack import SnowpackReading

START = datetime(2026, 11, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    "celsius,band",
    [(None, "unknown"), (float("nan"), "unknown"), (-1, "freezing"),
     (0, "freezing"), (2, "near_freezing"), (2.1, "above_freezing")],
)
def test_temperature_bands(celsius: float | None, band: TemperatureBand) -> None:
    signal = analyze_temperature(celsius)

    assert signal.band == band
    assert signal.celsius == (None if band == "unknown" else celsius)


def sample(hour: int, celsius: float | None) -> WeatherObservation:
    return WeatherObservation(
        observed_at=START + timedelta(hours=hour),
        temperature_c=celsius,
        wind_speed_kmh=None,
        description=None,
        precipitation_last_hour_mm=None,
    )


def test_freeze_thaw_adjusts_elevation_and_ignores_jitter_and_long_gaps() -> None:
    history = [sample(9, 8), sample(1, 6.4), sample(3, 5), sample(0, 5), sample(2, 8)]
    signal = detect_freeze_thaw(history, station_elevation_m=100, target_elevation_m=1100)

    assert signal.comparable_pairs == 2
    assert signal.thaws == 1
    assert signal.refreezes == 1


def test_freeze_thaw_has_no_comparable_pairs_without_elevation() -> None:
    signal = detect_freeze_thaw([sample(1, 2), sample(2, -2)], None, 1100)

    assert signal.comparable_pairs == 0
    assert signal.thaws == signal.refreezes == 0


def precipitation(millimeters: float | None, *, complete: bool = False) -> PrecipitationSummary:
    return PrecipitationSummary(
        starts_at=START,
        ends_at=START + timedelta(days=1),
        measured_mm=millimeters,
        measured_hours=24 if complete else int(millimeters is not None),
        complete=complete,
    )


def test_ice_risk_combines_moisture_and_refreezing() -> None:
    cycle = FreezeThawSignal(comparable_pairs=2, thaws=0, refreezes=1, freezing_samples=1)
    assert assess_ice(analyze_temperature(-1), cycle, precipitation(2)).level == "high"
    assert assess_ice(analyze_temperature(1), cycle, precipitation(2)).level == "moderate"
    assert assess_ice(analyze_temperature(-1), cycle, precipitation(None)).level == "unknown"


def test_low_ice_risk_requires_warm_readings_and_complete_dry_coverage() -> None:
    warm = FreezeThawSignal(comparable_pairs=2, thaws=0, refreezes=0, freezing_samples=0)
    assert assess_ice(analyze_temperature(8), warm, precipitation(0, complete=True)).level == "low"
    assert assess_ice(analyze_temperature(8), warm, precipitation(0)).level == "unknown"


def snow(depth: float | None, water: float | None) -> SnowpackReading:
    return SnowpackReading(
        station_triplet="679:WA:SNTL",
        station_name="Paradise",
        observed_on=START.date(),
        snow_depth_mm=depth,
        snow_water_equivalent_mm=water,
    )


def test_snow_risk_distinguishes_reported_snow_and_missing_snowpack() -> None:
    assert assess_snow(analyze_temperature(1), snow(100, None)).level == "high"
    assert assess_snow(analyze_temperature(8), snow(100, None)).level == "moderate"
    assert assess_snow(analyze_temperature(8), snow(0, 0)).level == "low"
    assert assess_snow(analyze_temperature(8), snow(0, None)).level == "unknown"
    assert assess_snow(analyze_temperature(-4), None).level == "unknown"


def test_mud_risk_accounts_for_rain_and_possible_snowmelt() -> None:
    thaw = FreezeThawSignal(comparable_pairs=1, thaws=1, refreezes=0, freezing_samples=1)
    warm = analyze_temperature(4)
    assert assess_mud(warm, thaw, precipitation(10), None).level == "high"
    assert assess_mud(warm, thaw, precipitation(1), None).level == "moderate"
    assert assess_mud(warm, thaw, precipitation(None), snow(20, None)).level == "moderate"
    assert assess_mud(analyze_temperature(-3), thaw, precipitation(10), None).level == "unknown"


@pytest.mark.parametrize(
    "sustained,gust,level",
    [(50, None, "high"), (None, 65, "high"), (30, None, "moderate"),
     (12, 40, "moderate"), (0, 0, "low"), (12, None, "unknown")],
)
def test_wind_exposure_uses_available_station_measurements(
    sustained: float | None, gust: float | None, level: str
) -> None:
    observation = sample(1, 4).model_copy(update={"wind_speed_kmh": sustained, "wind_gust_kmh": gust})
    assert assess_wind(observation).risk.level == level
