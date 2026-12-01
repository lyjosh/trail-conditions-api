from datetime import UTC, datetime, timedelta

import pytest

from trail_conditions.condition_rules import TemperatureBand, analyze_temperature, detect_freeze_thaw
from trail_conditions.nws import WeatherObservation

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
