from datetime import UTC, datetime, timedelta

from trail_conditions.nws import WeatherObservation
from trail_conditions.precipitation import summarize_precipitation

START = datetime(2026, 11, 29, tzinfo=UTC)


def reading(minutes: int, amount: float | None) -> WeatherObservation:
    return WeatherObservation(
        observed_at=START + timedelta(minutes=minutes),
        temperature_c=None,
        wind_speed_kmh=None,
        description=None,
        precipitation_last_hour_mm=amount,
    )


def test_precipitation_excludes_overlapping_intervals() -> None:
    observations = [reading(60, 1.1), reading(90, 99), reading(120, 0), reading(150, 2)]
    result = summarize_precipitation(observations, START, START + timedelta(hours=2))

    assert result.measured_mm == 1.1
    assert result.measured_hours == 2
    assert result.complete is True


def test_precipitation_distinguishes_missing_from_measured_zero() -> None:
    end = START + timedelta(hours=2)
    missing = summarize_precipitation([reading(120, None)], START, end)
    partial = summarize_precipitation([reading(120, 0)], START, end)

    assert missing.measured_mm is None
    assert missing.measured_hours == 0
    assert missing.complete is False
    assert partial.measured_mm == 0
    assert partial.measured_hours == 1
    assert partial.complete is False


def test_precipitation_preserves_a_positive_trace_in_a_complete_window() -> None:
    end = START + timedelta(hours=2)
    result = summarize_precipitation([reading(60, 0), reading(120, 0.004)], START, end)

    assert result.measured_mm == 0.004
    assert result.measured_hours == 2
    assert result.complete is True
