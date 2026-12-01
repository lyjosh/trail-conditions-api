from datetime import date, timedelta

import pytest

from trail_conditions.daylight import calculate_solar_times, estimate_daylight


@pytest.mark.parametrize("day,offset,sunrise_hour", [
    (date(2026, 6, 21), -7, 5),
    (date(2026, 12, 21), -8, 7),
])
def test_solar_times_follow_pacific_date_and_season(day: date, offset: int, sunrise_hour: int) -> None:
    solar = calculate_solar_times(47.4347, -121.7687, day)
    assert solar.sunrise_at is not None and solar.sunset_at is not None
    assert solar.sunrise_at.date() == solar.sunset_at.date() == solar.local_date == day
    assert solar.sunrise_at.hour == sunrise_hour
    assert solar.sunrise_at.utcoffset() == timedelta(hours=offset)
    assert solar.sunrise_at < solar.sunset_at


def test_missing_solar_events_remain_unknown() -> None:
    solar = calculate_solar_times(90, -121, date(2026, 12, 21))
    assert solar.sunrise_at is None and solar.sunset_at is None


def test_remaining_daylight_is_bounded_by_sunrise_and_sunset() -> None:
    solar = calculate_solar_times(47.4347, -121.7687, date(2026, 12, 21))
    assert solar.sunrise_at is not None and solar.sunset_at is not None

    before = estimate_daylight(solar, solar.sunrise_at - timedelta(hours=1))
    during = estimate_daylight(solar, solar.sunset_at - timedelta(minutes=90))
    after = estimate_daylight(solar, solar.sunset_at + timedelta(hours=1))

    assert before.total_minutes == before.remaining_minutes
    assert before.total_minutes is not None and 490 < before.total_minutes < 520
    assert during.remaining_minutes == 90
    assert after.remaining_minutes == 0
