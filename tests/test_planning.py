from datetime import UTC, datetime, timedelta

import pytest

from trail_conditions.daylight import SolarTimes, estimate_daylight
from trail_conditions.planning import daylight_hiking_window, estimate_hike_minutes


@pytest.mark.parametrize("distance,ascent,pace,minutes", [
    (8, 600, 4, 180),
    (8, 0, 2, 240),
    (1.01, 0, 4, 16),
])
def test_hike_duration_uses_distance_ascent_and_pace(
    distance: float, ascent: int, pace: float, minutes: int
) -> None:
    assert estimate_hike_minutes(distance, ascent, pace) == minutes


def test_hike_duration_rejects_nonpositive_pace() -> None:
    with pytest.raises(ValueError, match="Pace"):
        estimate_hike_minutes(3, 100, 0)


def test_hiking_window_honors_start_time_duration_and_both_daylight_buffers() -> None:
    rise = datetime(2026, 12, 1, 15, tzinfo=UTC)
    setting = rise + timedelta(hours=9)
    solar = SolarTimes(local_date=rise.date(), sunrise_at=rise, sunset_at=setting)
    daylight = estimate_daylight(solar, rise)
    window = daylight_hiking_window(daylight, 120, rise)
    late = daylight_hiking_window(daylight, 120, setting - timedelta(hours=1))

    assert window is not None
    assert window.earliest_start_at == rise + timedelta(minutes=30)
    assert window.finish_by_at == setting - timedelta(minutes=30)
    assert window.latest_start_at == setting - timedelta(minutes=150)
    assert late is None
